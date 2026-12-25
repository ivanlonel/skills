#!/usr/bin/env python3
"""Check the forms (.ui files) of a QGIS plugin, and take pictures of its windows.

  python3 check_ui.py lint PATH... [--lang en]
  <QGIS's Python> check_ui.py render TARGET... --out DIR [--no-long-text]
  python3 check_ui.py --self-test

lint needs only Python 3.9 or later. PATH is a form, or a folder with forms.

render needs the Python of QGIS 4. It takes one picture of each TARGET in each
theme, and one with longer texts. NAME-all.png has them side by side. TARGET is
a form, or a Python file with a generator pictures() that yields (name, widget).
Start it in the root directory of the plugin's repository, so that a TARGET can
import the plugin.

Exit status: 0 = no errors (warnings can exist), 1 = errors, 2 = usage error.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import ctypes
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import NamedTuple
from xml.parsers import expat


class Finding(NamedTuple):
    """One problem in a form."""

    line: int
    severity: str   # "error" or "warning"
    rule: str
    message: str    # what is wrong, and how to fix it


# Errors: the form does not load, loses something without a warning, or is
# unreadable in a theme. All other rules are warnings.
ERRORS = frozenset("""xml fixed-color duplicate-name hidden-method spacer-size-hint custom-widget
    combo-filters dropped-icon missing-object no-layout annotation""".split())

# The lowercase methods of QWidget, QDialog, QgsOptionsPageWidget, and
# QgsOptionsDialogBase in QGIS 4.4. A dock also has features() and widget().
METHODS = frozenset("""accept accepted actions apply cancel children close create cursor depth destroy
    destroyed disconnect done event exec find finished font geometry grab height hide inherits
    layout locale lower mask metric move open palette parent pos property raise_ receivers rect reject
    rejected render repaint resize result screen scroll sender show size style thread tr update width
    window x y""".split())
DOCK_METHODS = frozenset(("features", "widget"))

# ponytail: the color names that people type, not all 148 of Qt ("wheat" passes).
COLOR = re.compile(
    r"#[0-9a-f]{3,8}\b|\b(?:rgb|hsl|hsv)a?\(|(?<![\w-])[a-z]*(?:black|white|smoke|gr[ae]y|silver|red|"
    r"maroon|brown|orange|gold|yellow|olive|lime|green|teal|cyan|aqua|blue|navy|indigo|violet|purple|"
    r"magenta|fuchsia|pink)(?![\w-])", re.IGNORECASE)

SMALL_WORDS = frozenset("""a an the and but for nor or so yet as if than at by down from in into like near
    of off on onto out over past per till to up upon via vs with""".split())

OBJECTS = ("widget", "layout", "action", "actiongroup", "buttongroup")
BUTTONS = ("QPushButton", "QToolButton", "QCheckBox", "QRadioButton", "QCommandLinkButton")
INPUTS = frozenset("""QLineEdit QTextEdit QPlainTextEdit QComboBox QFontComboBox QSpinBox QDoubleSpinBox
    QDateEdit QTimeEdit QDateTimeEdit QKeySequenceEdit QSlider QDial QListWidget QListView QTableWidget
    QTableView QTreeWidget QTreeView""".split())
QGIS_VERSIONS = ("QScrollArea", "QTableView", "QSpinBox", "QDoubleSpinBox", "QDateTimeEdit", "QDateEdit",
                 "QTimeEdit")
LAYOUT_NOT_NEEDED = ("QTabWidget", "QStackedWidget", "QToolBox", "QSplitter", "QScrollArea", "QDockWidget",
                     "QMainWindow", "QMdiArea", "QWizard", "QMenuBar", "QMenu", "QToolBar")
CONNECTIONS = {("accepted()", "accept()"), ("rejected()", "reject()"), ("toggled(bool)", "setEnabled(bool)"),
               ("currentRowChanged(int)", "setCurrentIndex(int)")}
BOX_BUTTONS = ("ok", "cancel", "close", "apply", "cancelar", "fechar", "cerrar", "aplicar")


def parse(data: bytes) -> tuple[ET.Element, dict[ET.Element, int]]:
    """Parse a form. Gives the root, and the line of each element."""
    lines, builder, parser = {}, ET.TreeBuilder(), expat.ParserCreate()

    def start(tag, attributes):
        lines[builder.start(tag, attributes)] = parser.CurrentLineNumber

    parser.StartElementHandler = start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    parser.Parse(data, True)
    return builder.close(), lines


def prop(node: ET.Element, name: str, kind: str, tag: str = "property") -> ET.Element | None:
    """The value of a property: the element <kind> in <property name="...">."""
    return node.find(f"{tag}[@name='{name}']/{kind}")


class Form:
    """A parsed form, with the lookups that the rules need."""

    def __init__(self, data: bytes) -> None:
        self.root, self.lines = parse(data)
        self.parents = {child: node for node in self.root.iter() for child in node}
        self.widgets = list(self.root.iter("widget"))
        self.top = self.widgets[0] if self.widgets else self.root
        self.extends = {c.findtext("class"): c.findtext("extends") for c in self.root.iter("customwidget")}

    def base(self, widget: ET.Element) -> str:
        """The Qt class behind a widget, such as QComboBox for QgsMapLayerComboBox."""
        name = widget.get("class", "")
        return self.extends.get(name) or re.sub("^Qgs", "Q", name)

    def is_input(self, widget: ET.Element) -> bool:
        """True if the user enters or chooses something in the widget."""
        name, base = widget.get("class", ""), self.base(widget)
        if name in ("QgsMessageBar", "QgsMapCanvas"):
            return False
        return base in INPUTS or name.startswith("Qgs") and base in ("QWidget", "QToolButton", "QPushButton")

    def next_to(self, widget: ET.Element) -> ET.Element | None:
        """The widget after this one: in the same row of a grid, or in the same box."""
        item = self.parents.get(widget)
        if item is None or item.tag != "item":
            return None
        items = self.parents[item].findall("item")
        if item.get("row") is None:
            later = items[items.index(item) + 1:]
        else:
            row = [i for i in items if i.get("row") == item.get("row")]
            row.sort(key=lambda i: int(i.get("column", 0)))
            later = row[row.index(item) + 1:]
        return next(later[0].iter("widget"), None) if later else None

    def texts(self):
        """Each text that a user can read: (property, its owner, its name, text without markup)."""
        for node in self.root.iter():
            string = node.find("string") if node.tag in ("property", "attribute") else None
            if string is None or string.get("notr") == "true" or node.get("name") == "styleSheet":
                continue
            text = re.sub(r"<[^>]*>", " ", string.text or "")
            text = re.sub(r"&(.)", r"\1", text).strip()
            if text:
                yield node, self.parents[node], node.get("name", ""), text


def name_rules(form: Form, annotated: frozenset[str]):
    """Rules about object names, and about everything that refers to one."""
    seen, methods = {}, METHODS | DOCK_METHODS if form.base(form.top) == "QDockWidget" else METHODS
    for node in form.root.iter():
        name = node.get("name")
        if node.tag not in OBJECTS or not name:
            continue
        if name in seen:
            yield node, "duplicate-name", (
                f"“{name}” is also the name of the object in line {form.lines[seen[name]]}. Qt renames this "
                "one without a warning. Give it its own name")
        seen.setdefault(name, node)
        if name in methods and node is not form.top:
            yield node, "hidden-method", f"“{name}” replaces the method {name}() of the window. Rename it"
        if node.tag == "widget" and (node.get("class") in BUTTONS or form.is_input(node)):
            default = re.sub("^Q(?!gs)|^Qgs", "", node.get("class", ""))
            if re.fullmatch(rf"m{default}(_\d+)?|{default[:1].lower() + default[1:]}(_\d+)?", name):
                yield node, "default-name", f"“{name}” is a default name. Say what the widget is for"
    for name in sorted(annotated - seen.keys()):
        yield form.top, "annotation", (
            f"the Python class expects “{name}”, but the form has no such object. Use one name in both files")
    window, title = form.top.get("name"), form.root.findtext("class")
    for node in form.root.iter():
        buddy = node.tag == "cstring" and form.parents[node].get("name") == "buddy"
        name = (node.text or "").strip()
        if node.tag in ("sender", "receiver") and name in (window, title):
            if name != title:  # PyQt finds the window only by <class>
                yield node, "missing-object", f"in a connection, the window has the name of <class>: “{title}”"
        elif (buddy or node.tag in ("tabstop", "sender", "receiver")) and name not in seen:
            yield node, "missing-object", f"the form has no object “{name}”. Correct the name, or remove the line"


def widget_rules(form: Form):
    """Rules about the choice of widgets, and about their places."""
    for widget in form.widgets:
        name, base = widget.get("class", ""), form.base(widget)
        inner, layout = widget.find("widget"), widget.find("layout")
        if not re.match(r"Q[A-Z]|Line$", name) and name not in form.extends:
            yield widget, "custom-widget", (
                f"{name} has no <customwidget> entry, so the form does not load. Add one, with the header "
                "“qgis.gui” for a QGIS widget")
        if inner is not None and layout is None and base not in LAYOUT_NOT_NEEDED:
            yield widget, "no-layout", (
                f"“{widget.get('name')}” has child widgets but no layout, so they do not move or grow. "
                "Put them in a layout")
        if name in QGIS_VERSIONS:
            yield widget, "qgis-widget", f"use Qgs{name[1:]}, the QGIS version of {name}"

        text = getattr(prop(widget, "text", "string"), "text", None)
        if prop(widget, "icon", "iconset") is not None:
            tip = prop(widget, "toolTip", "string")
            style = getattr(prop(widget, "toolButtonStyle", "enum"), "text", None) or ""
            if name == "QPushButton" and not text:
                yield widget, "icon-button", (
                    "a push button with only an icon. Use a QToolButton, with its name in “text” and a tooltip")
            elif name == "QToolButton" and not (text and (tip is not None or "Text" in style)):
                yield widget, "icon-button", (
                    f"the icon button “{widget.get('name')}” needs a tooltip, and its name in “text”")
        if name == "QPushButton" and (text or "").replace("&", "").strip().lower() in BOX_BUTTONS:
            yield widget, "button-box", (
                f"put the button “{text}” in a QDialogButtonBox, which knows the order of each platform")

        if base == "QGroupBox":
            leaves = [w for w in widget.iter("widget") if w is not widget and w.find(".//widget") is None]
            checkable = getattr(prop(widget, "checkable", "bool"), "text", "") == "true"
            if len(leaves) == 1 and not checkable:
                if not (leaves[0].get("class", "").startswith("Qgs") and form.base(leaves[0]) == "QWidget"):
                    yield widget, "single-group", "a group box with one widget. Remove the box, and use a label"
        if base == "QTabWidget":
            pages = widget.findall("widget")
            icons = sum(prop(page, "icon", "iconset", "attribute") is not None for page in pages)
            if any(form.base(w) == "QTabWidget" for w in widget.iter("widget") if w is not widget):
                yield widget, "nested-tabs", "tabs inside tabs. Use a side list for the outer level, or one level"
            if len(pages) > 3:
                yield widget, "many-tabs", f"{len(pages)} tabs. Use a side list for four or more sections"
            if 0 < icons < len(pages):
                yield widget, "tab-icons", "only some tabs have an icon. Give one to each tab, or to none"


def property_rules(form: Form):
    """Rules about single properties, spacers, and connections."""
    for node in form.root.iter():
        owner, name = form.parents.get(node, form.root), node.get("name", "")
        if node.tag == "iconset" and len(node) and not node.text and not node.get("theme"):
            yield node, "dropped-icon", "PyQt drops this icon. Put a line break between <iconset> and its first child"
        elif node.tag == "spacer" and prop(node, "sizeHint", "size") is None:
            yield node, "spacer-size-hint", f"the spacer “{name}” has no sizeHint, so the form does not load. Add one"
        elif node.tag == "connection":
            signal, slot = node.findtext("signal"), node.findtext("slot")
            if (signal, slot) not in CONNECTIONS:
                yield node, "connection", f"connect {signal} in Python, where a developer looks for it"
        if node.tag != "property":
            continue
        if name == "palette":
            yield node, "fixed-color", "a palette with fixed colors is unreadable in some themes. Remove it"
        elif name == "styleSheet":
            sheet = node.findtext("string") or ""
            values = re.findall(r":([^;{}]*)(?=[;}]|$)", sheet)
            if any(COLOR.search(value) for value in values):
                yield node, "fixed-color", (
                    "a fixed color is unreadable in some themes. Remove it, or use palette(...) if you must")
            elif sheet.strip():
                yield node, "style-sheet", "a style sheet works against the theme. Use a property or a layout instead"
        elif name == "font" and (node.find("font/family") is not None or node.find("font/pointsize") is not None):
            yield node, "font", "a fixed font or size ignores the settings of the user. Remove it"
        elif name in ("minimumSize", "maximumSize") and owner is not form.top:
            if any(size.text not in ("0", "16777215") for size in node.iterfind("size/*")):
                yield node, "fixed-size", "a fixed size cuts off longer text and larger fonts. Use the layout"
        elif name in ("filters", "geometry"):
            combo = owner.get("class") in ("QgsMapLayerComboBox", "QgsFieldComboBox", "QgsFieldExpressionWidget")
            if name == "filters" and combo:
                yield node, "combo-filters", "“filters” stops the form from loading. Call setFilters() in Python"
            size = [int(node.findtext(f"rect/{side}") or 0) for side in ("width", "height")]
            window = owner is form.top and form.base(owner) in ("QDialog", "QMainWindow")
            if name == "geometry" and window and (size[0] > 1000 or size[1] > 580):
                yield node, "open-size", "the window opens larger than 1000 × 580. Make it smaller, or let it scroll"


def text_kind(owner: ET.Element, name: str) -> str:
    """How a text is written: like a title, like a sentence, or in a way that nobody checks."""
    if name in ("windowTitle", "title", "label"):
        return "title"
    if name in ("toolTip", "statusTip", "whatsThis", "placeholderText"):
        return "sentence"
    if name == "text":
        if owner.tag in ("action", "item", "column", "row"):
            return "title"
        return {"QPushButton": "title", "QToolButton": "title", "QCommandLinkButton": "title", "QLabel": "sentence",
                "QCheckBox": "sentence", "QRadioButton": "sentence"}.get(owner.get("class", ""), "")
    return ""


def wrong_case(text: str, kind: str, lang: str) -> bool:
    """True if the capitals of a text do not fit its kind and language."""
    words = []
    for sentence in re.split(r"[.!?:]\s+|\n", re.sub(r"\([^)]*\)", " ", text)):
        words += [word.strip(".,;:!?…“”\"'[]") for word in sentence.split()[1:]]
    # Leave out codes, units, and words such as QGIS or PostGIS, which keep their own case.
    words = [w for w in words if re.fullmatch(r"[^\W\d_](?:[^\W\d_]|['’-])+", w) and w[1:].islower()]
    if lang == "en":
        words = [w for w in words if w.lower() not in SMALL_WORDS]
    else:
        # ponytail: length instead of a word list for each language, so a short noun can pass.
        words = [w for w in words if w[0].isupper() or len(w) > 4]
    capitals = sum(w[0].isupper() for w in words)
    if lang == "en" and kind == "title":
        return capitals < len(words)
    return capitals == len(words) and capitals > (1 if lang == "en" else 0)


def text_rules(form: Form, lang: str):
    """Rules about the texts that a user reads."""
    for node, owner, name, text in form.texts():
        kind, cls = text_kind(owner, name), owner.get("class", "")
        following = form.next_to(owner) if cls == "QLabel" and name == "text" else None
        if "..." in text:
            yield node, "ellipsis", f"“{text}”: write “…” (one character) instead of three dots"
        if text.endswith(":") and (kind == "sentence" and name == "text" or name == "title"):
            if following is None or following.get("class") != "QLabel":
                yield node, "colon", f"“{text}”: remove the colon"
        if kind and lang != "de" and wrong_case(text, kind, lang):  # German nouns have capitals
            if lang != "en":
                hint = "use sentence case, except for names"
            elif kind == "title":
                hint = "use title case in English titles, buttons, menus, and items"
            else:
                hint = "use sentence case in English labels, checkboxes, and tooltips, except for names"
            yield node, "case", f"“{text}”: {hint}"
        explains = text.endswith(".") or prop(owner, "wordWrap", "bool") is not None
        if following is not None and form.is_input(following) and not explains:
            if prop(owner, "buddy", "cstring") is None:
                yield owner, "buddy", f"“{text}” has no buddy. Set it to “{following.get('name')}”"


def lint_form(data: bytes, lang: str = "en", annotated: frozenset[str] = frozenset()) -> list[Finding]:
    """Check one form. annotated: the names of the widgets that its Python class expects."""
    try:
        form = Form(data)
    except expat.ExpatError as error:
        return [Finding(error.lineno, "error", "xml", f"the file is not valid XML: {error}")]
    if (form.root.tag, form.root.get("version")) != ("ui", "4.0") or not form.widgets or not form.root.findtext("class"):
        return [Finding(1, "error", "xml", 'a form needs <ui version="4.0">, a <class>, and a top-level <widget>')]
    found = [*name_rules(form, annotated), *widget_rules(form), *property_rules(form), *text_rules(form, lang)]
    return sorted(Finding(form.lines[node], "error" if rule in ERRORS else "warning", rule, message)
                  for node, rule, message in found)


def loads_form(value: ast.AST, form: Path, same_stem: bool) -> bool:
    """True if an expression is uic.loadUiType() for this form."""
    for call in ast.walk(value):
        if isinstance(call, ast.Call) and ast.unparse(call.func).endswith("loadUiType"):
            texts = [c.value for c in ast.walk(call) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
            names = [Path(text).name for text in texts if text.endswith(".ui") and text != ".ui"]
            return form.name in names if names else same_stem
    return False


def annotated_names(form: Path) -> frozenset[str]:
    """The widgets that the Python class of a form expects: its annotations without a value."""
    names = set()
    for module in sorted(form.parent.glob("*.py")):
        source, same_stem = module.read_bytes(), module.stem == form.stem
        if not same_stem and form.name.encode() not in source:
            continue
        try:
            nodes = list(ast.walk(ast.parse(source)))
        except (SyntaxError, ValueError):
            continue
        targets = [n.targets[0] for n in nodes if isinstance(n, ast.Assign) and loads_form(n.value, form, same_stem)]
        bases = {ast.unparse(t.elts[0] if isinstance(t, ast.Tuple) else t) for t in targets}
        for node in nodes:
            if isinstance(node, ast.ClassDef) and bases & {ast.unparse(base) for base in node.bases}:
                own = {a.attr for a in ast.walk(node) if isinstance(a, ast.Attribute) and isinstance(a.ctx, ast.Store)}
                names |= {a.target.id for a in node.body if isinstance(a, ast.AnnAssign) and a.value is None
                          and isinstance(a.target, ast.Name) and not a.target.id.startswith("_")} - own
    return frozenset(names)


def lint(paths: list[str], lang: str) -> int:
    """Check forms, and all forms in folders. Prints the findings."""
    forms, findings = [], []
    for path in map(Path, paths):
        if not path.exists():
            print(f"{path}: no such file or folder")
            return 2
        inside = [p for p in path.rglob("*.ui") if not any(part.startswith(".") for part in p.relative_to(path).parts)]
        forms += [path] if path.is_file() else sorted(inside)
    for form in forms:
        for finding in lint_form(form.read_bytes(), lang, annotated_names(form)):
            findings.append(finding)
            print(f"{form}:{finding.line}: {finding.severity}: {finding.rule}: {finding.message}")
    if not findings:
        print(f"OK: {len(forms)} form{'s' * (len(forms) != 1)} checked")
    return 1 if any(finding.severity == "error" for finding in findings) else 0


# --- Render (needs QGIS) -----------------------------------------------------

# Each variant: a theme of QGIS, and a color scheme of Qt ("" = the theme decides).
VARIANTS = {
    "light": ("default", "Light"),
    "dark": ("default", "Dark"),
    "night-mapping": ("Night Mapping", ""),
    "blend-of-gray": ("Blend of Gray", ""),
    "long-text": ("default", "Light"),
}
TIME_LIMIT = 180  # seconds
WHICH_PYTHON = ("Start this script with the Python of QGIS 4 or later: bin\\python-qgis.bat in the QGIS folder on "
                "Windows, the python3 that can import qgis.core on Linux, Contents/MacOS/python in the QGIS app on macOS")


def render(targets: list[str], out: str, long_text: bool) -> int:
    """Take the pictures of each target, with one process for each variant."""
    try:
        from qgis.core import Qgis
    except ImportError:
        print(f"This Python cannot import QGIS. {WHICH_PYTHON}")
        return 2
    if Qgis.versionInt() < 40000:
        print(f"This is the Python of QGIS {Qgis.version()}. {WHICH_PYTHON}")
        return 2
    for target in targets:
        if not Path(target).is_file() or Path(target).suffix not in (".ui", ".py"):
            print(f"{target}: not a .ui or .py file")
            return 2
    Path(out).mkdir(parents=True, exist_ok=True)

    environment = dict(os.environ, PYTHONUTF8="1")
    if sys.platform in ("win32", "darwin"):
        environment.pop("QT_QPA_PLATFORM", None)  # "offscreen" draws boxes instead of text on Windows
    elif not environment.get("DISPLAY") and not environment.get("WAYLAND_DISPLAY"):
        environment["QT_QPA_PLATFORM"] = "offscreen"
    variants = [variant for variant in VARIANTS if long_text or variant != "long-text"]
    lines, windows, failed = [], {}, False
    with tempfile.TemporaryDirectory(prefix="check_ui", ignore_cleanup_errors=True) as profiles:
        children = [subprocess.Popen(
            [sys.executable, "-B", __file__, "--render-child", variant, out, *targets],
            env=dict(environment, QGIS_CUSTOM_CONFIG_PATH=str(Path(profiles, variant)), TMPDIR=profiles),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
            for variant in variants]
        for variant, child in zip(variants, children):
            try:
                output, errors = child.communicate(timeout=TIME_LIMIT)
            except subprocess.TimeoutExpired:
                child.kill()
                output, errors = child.communicate()
                errors = f"no end after {TIME_LIMIT} seconds. Does a target call exec()?"
            for line in output.splitlines():
                window, is_picture, _ = line.partition(f"-{variant}.png")
                if is_picture:
                    windows.setdefault(window, []).append(variant)
                else:
                    lines.append(line)
            if child.returncode not in (0, 1):
                lines += [f"{variant}: error: the process stopped with exit status {child.returncode}",
                          *errors.splitlines()[-8:]]
            failed |= child.returncode != 0
    lines += [make_sheet(window, made) for window, made in windows.items()]
    print("\n".join(dict.fromkeys(lines)))  # each variant reports the same problems
    return 1 if failed else 0


def make_sheet(window: str, variants: list[str]) -> str:
    """Put the pictures of one window into one file, two in a row, and describe it."""
    from qgis.PyQt.QtGui import QColor, QImage, QPainter

    images = [QImage(f"{window}-{variant}.png") for variant in variants]
    width = max(image.width() for image in images) + 10
    height = max(image.height() for image in images) + 10
    sheet = QImage(2 * width, (len(images) + 1) // 2 * height, QImage.Format.Format_RGB32)
    sheet.fill(QColor("steelblue"))  # no theme has this color
    painter = QPainter(sheet)
    for index, image in enumerate(images):
        painter.drawImage(index % 2 * width, index // 2 * height, image)
    painter.end()
    sheet.save(f"{window}-all.png")
    return f"{window}-all.png: {', '.join(variants)}"


def render_child(variant: str, out: str, *targets: str) -> None:
    """Take the pictures for one variant.

    A process has only one theme, because colors of the first theme stay after a change.
    """
    from qgis.core import QgsApplication
    from qgis.gui import QgsGui
    from qgis.PyQt import uic
    from qgis.PyQt.QtCore import QFile, Qt, QTranslator
    from qgis.PyQt.QtGui import QGuiApplication
    from qgis.PyQt.QtWidgets import QDialog, QDockWidget, QMainWindow, QVBoxLayout

    class LongText(QTranslator):
        """Makes each text 40 % longer. If the last bracket is not visible, the text is cut off."""

        def translate(self, context, text, *_):
            return f"[{text}{'~' * (len(text) * 2 // 5)}]"

        def isEmpty(self):
            return False

    app = QgsApplication([], True)
    app.initQgis()
    QgsGui.editorWidgetRegistry().initEditors()  # without it, an attribute form crashes
    sys.path[:0] = [os.getcwd()]
    sys.path.append(str(Path(QgsApplication.pkgDataPath(), "python", "plugins")))  # for "import processing"
    theme, scheme = VARIANTS[variant]
    if scheme:
        QGuiApplication.styleHints().setColorScheme(Qt.ColorScheme[scheme])
    QgsApplication.setUITheme(theme)
    if variant == scheme.lower() and (app.palette().window().color().lightness() > 127) != (scheme == "Light"):
        print(f"{variant}: note: no picture, because this system has no {variant} color scheme here")
        end_process(0)
    translator = LongText()
    if variant == "long-text":
        app.installTranslator(translator)
    keep, saved, problems = [], set(), []

    def problem(target, text):
        problems.append(target)
        print(f"{target}: error: {text}")

    def load(path):
        """Open a form as a window. Only setupUi() finds most faults."""
        form_class, base = uic.loadUiType(path)
        window = type("Window", (base, form_class), {})()
        window.setupUi(window)
        return window

    def pictures(target):
        """Each (name, widget) of a target."""
        path = Path(target)
        if path.suffix == ".ui":
            for node in parse(path.read_bytes())[0].iter("iconset"):
                for icon in {text.strip() for text in node.itertext()} - {""}:
                    if not (QFile.exists(icon) if icon.startswith(":") else (path.parent / icon).exists()):
                        problem(target, f"the icon {icon} does not exist, and Qt shows nothing for it")
            yield path.stem, load(path)
        else:
            spec = importlib.util.spec_from_file_location(path.stem, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            yield from module.pictures()

    def save(target, name, widget):
        """Show a widget, but not on the screen, and save its picture."""
        window = widget.window()
        if window is widget and not isinstance(widget, (QDialog, QMainWindow)):
            size = widget.size() if widget.testAttribute(Qt.WidgetAttribute.WA_Resized) else None
            if isinstance(widget, QDockWidget):
                window = QMainWindow()
                window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, widget)
            else:
                window = QDialog()
                QVBoxLayout(window).addWidget(widget)
                size = size and size.grownBy(window.layout().contentsMargins())
            if size:  # if not, the window takes the size that its content needs
                window.resize(size)
        keep.append(window)
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.show()
        for _ in range(3):  # a new layout can need another round
            app.processEvents()
        stem = re.sub(r"[^\w.-]+", "-", name)
        file = Path(out, f"{stem}-{variant}.png")
        if file in saved or not window.grab().save(str(file)):
            problem(target, f"cannot save {file}. Give each picture its own name")
            return
        saved.add(file)
        print(file)

    def show_exception(*error):
        problem("exception", "".join(traceback.format_exception(*error, limit=-3)).strip())

    sys.excepthook = show_exception  # an exception in a slot stops PyQt without it
    for target in targets:
        try:
            for name, widget in pictures(target):
                keep.append(widget)
                save(target, name, widget)
        except ModuleNotFoundError as error:
            problem(target, f"{error}. Start this script in the folder that holds “{error.name}”")
        except Exception as error:
            text = f"does not load: {type(error).__name__}: {error}"
            problem(target, text if target.endswith(".ui") else traceback.format_exc(limit=-3).strip())
    end_process(1 if problems else 0)


def end_process(status: int) -> None:
    """End at once. QGIS can crash on a normal exit, and on Windows, os._exit() hangs in 1 of 60 processes."""
    sys.stdout.flush()
    if sys.platform == "win32":
        ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), status)  # -1: this process
    os._exit(status)


# --- Self-test ---------------------------------------------------------------

def _prop(name, value, kind="string", tag="property"):
    return f'<{tag} name="{name}"><{kind}>{value}</{kind}></{tag}>'


def _item(cls, name, inner="", place=""):
    return f'   <item{place}>\n    <widget class="{cls}" name="{name}">{inner}</widget>\n   </item>\n'


def _form(items, top="", after=""):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<ui version="4.0">\n <class>Test</class>\n'
            f' <widget class="QDialog" name="Test">\n{top}'
            f'  <layout class="QVBoxLayout" name="lyt_test">\n{items}  </layout>\n </widget>\n{after}</ui>\n')


def _custom(*classes):
    entries = "".join(f"<customwidget><class>{c}</class><extends>{b}</extends><header>qgis.gui</header>"
                      f"</customwidget>\n" for c, b in classes)
    return f" <customwidgets>\n{entries} </customwidgets>\n"


def _tabs(name, *pages):
    return _item("QTabWidget", name, "".join(
        f'<widget class="QWidget" name="{name}_{n}">{page}</widget>' for n, page in enumerate(pages)))


_ICON = "\n<normaloff>:/images/themes/default/mActionAdd.svg</normaloff>:/images/themes/default/mActionAdd.svg"
_PAGE = _prop("title", "Page", tag="attribute")
_GRID = '<layout class="QGridLayout" name="lyt_%s">%s</layout>'
_LAYERS = _custom(("QgsMapLayerComboBox", "QComboBox"))

CLEAN = _form(
    _item("QGroupBox", "grp_map", _prop("title", "Map") + _GRID % (
        "map",
        _item("QLabel", "lbl_layer", _prop("text", "Point layer with the new addresses") + _prop(
            "buddy", "cmb_layer", "cstring"), ' row="0" column="0"')
        + _item("QgsMapLayerComboBox", "cmb_layer", place=' row="0" column="1"')))
    + '   <item>\n    <spacer name="spc_end">\n     <property name="orientation">\n'
      "      <enum>Qt::Orientation::Vertical</enum>\n     </property>\n"
      '     <property name="sizeHint" stdset="0"><size><width>20</width><height>40</height></size></property>\n'
      "    </spacer>\n   </item>\n"
    + _item("QDialogButtonBox", "button_box", _prop(
        "standardButtons", "QDialogButtonBox::StandardButton::Cancel|QDialogButtonBox::StandardButton::Ok", "set")),
    top=_prop("windowTitle", "Layer") + "\n", after=_LAYERS)

# Each form breaks exactly one rule.
FAULTS = {
    "xml": '<ui version="4.0"><class>Test</class></ui>',
    "fixed-color": _form(_item("QLabel", "lbl_a", _prop("styleSheet", "QLabel { color: DarkRed }"))),
    "duplicate-name": _form(_item("QLabel", "lbl_a") + _item("QLabel", "lbl_a")),
    "hidden-method": _form(_item("QLineEdit", "result")),
    "spacer-size-hint": _form('<item><spacer name="spc_a">' + _prop(
        "orientation", "Qt::Orientation::Vertical", "enum") + "</spacer></item>"),
    "custom-widget": _form(_item("QgsFileWidget", "wdg_file")),
    "combo-filters": _form(_item("QgsMapLayerComboBox", "cmb_layer", _prop(
        "filters", "Qgis::LayerFilter::PointLayer", "set")), after=_LAYERS),
    "dropped-icon": _form(_item("QPushButton", "btn_add", _prop("text", "Add") + _prop(
        "icon", _ICON.strip(), "iconset"))),
    "missing-object": _form(_item("QLabel", "lbl_a", _prop("buddy", "txt_gone", "cstring"))),
    "no-layout": _form(_item("QFrame", "frm_a", '<widget class="QLineEdit" name="txt_a"/>')),
    "style-sheet": _form(_item("QLabel", "lbl_a", _prop("styleSheet", "color: palette(mid)"))),
    "font": _form(_item("QLabel", "lbl_a", "<property name='font'><font><pointsize>14</pointsize></font></property>")),
    "fixed-size": _form(_item("QLineEdit", "txt_a", _prop(
        "minimumSize", "<width>200</width><height>0</height>", "size"))),
    "colon": _form(_item("QCheckBox", "chk_a", _prop("text", "Keep the old layer:"))),
    "ellipsis": _form(_item("QPushButton", "btn_a", _prop("text", "Browse..."))),
    "case": _form(_item("QPushButton", "btn_a", _prop("text", "Open the map"))),
    "default-name": _form(_item("QPushButton", "pushButton_2", _prop("text", "Open"))),
    "qgis-widget": _form(_item("QSpinBox", "spn_a")),
    "buddy": _form(_item("QLabel", "lbl_a", _prop("text", "Name")) + _item("QLineEdit", "txt_a")),
    "icon-button": _form(_item("QToolButton", "btn_a", _prop("text", "Add") + _prop("icon", _ICON, "iconset"))),
    "single-group": _form(_item("QGroupBox", "grp_a", _GRID % ("a", _item("QLineEdit", "txt_a", place=' row="0" column="0"')))),
    "nested-tabs": _form(_tabs("tab_a", _GRID % ("a", _tabs("tab_b", _PAGE)))),
    "many-tabs": _form(_tabs("tab_a", *[_PAGE] * 4)),
    "tab-icons": _form(_tabs("tab_a", _PAGE, _PAGE + _prop("icon", _ICON, "iconset", "attribute"))),
    "button-box": _form(_item("QPushButton", "btn_ok", _prop("text", "&amp;OK"))),
    "connection": _form(_item("QPushButton", "btn_a", _prop("text", "Open")), after=(
        "<connections><connection><sender>btn_a</sender><signal>clicked()</signal><receiver>Test</receiver>"
        "<slot>show()</slot></connection></connections>")),
    "open-size": _form("", top=_prop("geometry", "<width>640</width><height>700</height>", "rect")),
}

# Each form looks like a fault, but is right.
FINE = {
    "a value label after its name": _form(_item("QFrame", "frm_a", _GRID % ("a", (
        _item("QLabel", "lbl_a", _prop("text", "Length:"), ' row="0" column="0"')
        + _item("QLabel", "lbl_b", _prop("text", "0 m"), ' row="0" column="1"'))))),
    "a push button with icon and text": _form(_item("QPushButton", "btn_a", _prop("text", "Add") + _prop(
        "icon", _ICON, "iconset"))),
    "a name that hides a method of docks only": _form(_item("QFrame", "widget")),
    "a large page": _form("", top=_prop("geometry", "<width>640</width><height>900</height>", "rect")).replace(
        "QDialog", "QWidget"),
    "a code in a title": _form(_item("QPushButton", "btn_a", _prop("text", "Convert to text/xml, a4_page"))),
    "a message bar after a label": _form(_item("QLabel", "lbl_a", _prop("text", "Name")) + _item(
        "QgsMessageBar", "mMessageBar"), after=_custom(("QgsMessageBar", "QWidget"))),
    "a theme icon": _form(_item("QPushButton", "btn_a", _prop("text", "Add") + (
        '<property name="icon"><iconset theme="list-add"><normaloff>.</normaloff></iconset></property>'))),
    "a checkable group": _form(_item("QGroupBox", "grp_a", _prop("checkable", "true", "bool") + _GRID % (
        "a", _item("QLineEdit", "txt_a", place=' row="0" column="0"')))),
    "a group with one compound widget": _form(_item("QGroupBox", "grp_a", _GRID % (
        "a", _item("QgsExtentWidget", "wdg_a", place=' row="0" column="0"'))), after=_custom(("QgsExtentWidget", "QWidget"))),
    "a title with small words": _form("", top=_prop("windowTitle", "Choose a Layer from the Map")),
    "names and units in a title": _form(_item("QPushButton", "btn_a", _prop("text", "Import from PostGIS (slow way)"))),
    "a code that nobody translates": _form(_item("QLabel", "lbl_a", '<property name="text"><string notr="true">'
                                                 "Geodetic Datum Name:</string></property>")),
    "an explanation above a field": _form(_item("QLabel", "lbl_a", _prop("text", "Type a name. It must be new."))
                                          + _item("QLineEdit", "txt_a")),
}

MODULE = '''
FORM_CLASS, _ = uic.loadUiType(Path(__file__).with_suffix(".ui"))
OTHER = uic.loadUiType(HERE / "other.ui")[0]
class Window(QDialog, FORM_CLASS):
    """A docstring."""
    changed = pyqtSignal()
    cmb_layer: QgsMapLayerComboBox
    cmb_gone: QComboBox
    count: int = 0
    route: str
    _cache: dict
    def __init__(self):
        self.route = ""
class Other(QDialog, OTHER):
    cmb_other: QComboBox
class Plain:
    size: int
'''


def self_test() -> int:
    def rules(xml, **options):
        return {f.rule for f in lint_form(xml.encode(), **options)}

    def button(text):
        return CLEAN.replace("   <item>\n    <spacer", _item("QPushButton", "btn_x", _prop("text", text))
                             + "   <item>\n    <spacer", 1)

    for rule, xml in FAULTS.items():
        assert rules(xml) == {rule}, (rule, lint_form(xml.encode()))
    for name, xml in FINE.items():
        assert lint_form(xml.encode()) == [], (name, lint_form(xml.encode()))
    assert lint_form(CLEAN.encode()) == [], lint_form(CLEAN.encode())
    old = b"\xef\xbb\xbf" + CLEAN.replace("Qt::Orientation::", "Qt::").replace("\n", "\r\n").encode()
    assert lint_form(old) == [], lint_form(old)
    dock = _form(_item("QFrame", "widget")).replace("QDialog", "QDockWidget")
    assert rules(dock) == {"hidden-method"}
    assert rules("<ui>") == rules('<ui version="3.0"/>') == {"xml"}
    broken = lint_form(CLEAN.replace("lbl_layer", "result").encode())
    assert [(f.line, f.severity) for f in broken] == [(9, "error")], broken

    assert rules(button("Salvar projeto")) == {"case"}
    assert rules(button("Salvar projeto"), lang="pt") == set()
    assert rules(button("Salvar Projeto"), lang="pt") == {"case"}
    assert rules(button("Nome da Camada"), lang="pt") == {"case"}
    assert rules(button("Neue Route"), lang="de") == set()
    other_name = CLEAN.replace('name="Test"', 'name="bus_routes_test"').replace("</ui>", (
        "<connections><connection><sender>button_box</sender><signal>accepted()</signal><receiver>%s</receiver>"
        "<slot>accept()</slot></connection></connections></ui>"))
    assert rules(other_name % "Test") == set()
    assert rules(other_name % "bus_routes_test") == {"missing-object"}
    assert rules(CLEAN.replace("Point layer with the new addresses", "Point Layer Name")) == {"case"}
    assert rules(CLEAN.replace("Point layer", "Point layer Name")) == set()
    assert rules(CLEAN, annotated=frozenset({"cmb_layer"})) == set()
    assert rules(CLEAN, annotated=frozenset({"cmb_gone"})) == {"annotation"}

    with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()) as output:
        folder = Path(temporary, "é x")
        folder.mkdir()
        (folder / "clean.ui").write_text(CLEAN, encoding="utf-8")
        assert main(["lint", str(folder / "clean.ui")]) == 0
        assert main(["lint", str(folder / "missing.ui")]) == 2
        (folder / "clean.py").write_text(MODULE, encoding="utf-8")
        assert annotated_names(folder / "clean.ui") == {"cmb_layer", "cmb_gone"}
        assert annotated_names(folder / "other.ui") == {"cmb_other"}
        assert main(["lint", str(folder / "clean.ui")]) == 1
        (folder / "clean.py").unlink()
        (folder / "faulty.ui").write_text(FAULTS["hidden-method"], encoding="utf-8")
        assert main(["lint", str(folder)]) == 1
        assert "faulty.ui:7: error: hidden-method: " in output.getvalue(), output.getvalue()

    example = Path(__file__).resolve().parents[1] / "assets" / "example" / "new_route_dialog.ui"
    names = annotated_names(example)
    assert "cmb_layer" in names and lint_form(example.read_bytes(), annotated=names) == []

    self_test_render()
    print("self-test: OK")
    return 0


def self_test_render() -> None:
    try:
        from qgis.PyQt.QtGui import QImage
    except ImportError:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            assert main(["render", __file__, "--out", "unused"]) == 2
        assert "python-qgis" in output.getvalue() and output.getvalue().count("\n") == 1, output.getvalue()
        print("render: skipped, no QGIS")
        return

    states = '''
import tempfile
from pathlib import Path
from qgis.PyQt.QtWidgets import QLabel, QVBoxLayout, QWidget
def pictures():
    Path("left behind.txt").write_text(tempfile.mkdtemp(), encoding="utf-8")  # as qgis.testing does
    label = QLabel("one")
    yield "first state", label
    label.setText("one line that is much wider")
    yield "second", label
    page = QWidget()
    text = QLabel("many words " * 30, wordWrap=True)
    QVBoxLayout(page).addWidget(text)
    yield "page", page
    assert text.height() >= text.heightForWidth(text.width()), "the page cuts its text"
'''
    enum = _form(_item("QLabel", "lbl_a", _prop("alignment", "Qt::AlignmentFlag::Nonsense", "set")))
    own = _form(_item("MyWidget", "wdg_own"), after=_custom(("MyWidget", "QWidget")).replace("qgis.gui", "my_widgets"))
    files = {"clean.ui": CLEAN, "wrong_enum.ui": enum, "wrong_icon.ui": FAULTS["icon-button"].replace(
        "mActionAdd", "noSuchIcon"), "own_widget.ui": own, "states.py": states}
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary, "é x")
        out = folder / "out"
        folder.mkdir()
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")

        def run(*targets, command=("render", "--out", "out"), **variables):
            result = subprocess.run([sys.executable, "-B", __file__, *command, *targets], cwd=folder, encoding="utf-8",
                                    errors="replace", capture_output=True, env=dict(os.environ, **variables))
            return result.returncode, result.stdout + result.stderr

        def picture(name):
            return QImage(str(out / name))

        status, output = run("wrong_enum.ui", "wrong_icon.ui", "own_widget.ui", "clean.ui")
        assert status == 1 and all(word in output for word in ("Nonsense", "noSuchIcon.svg", "my_widgets")), output
        assert output.count("Nonsense") == 1 and "Traceback" not in output and "no end" not in output, output
        no_dark = "no dark color scheme" in output  # for example, on Linux without a display
        made = {f"clean-{v}.png" for v in VARIANTS if not (v == "dark" and no_dark)}
        assert {p.name for p in out.glob("clean-*")} == made | {"clean-all.png"}, output
        assert picture("clean-light.png").pixelColor(3, 3).lightness() > 200
        assert no_dark or picture("clean-dark.png").pixelColor(3, 3).lightness() < 60
        assert picture("clean-long-text.png").width() > picture("clean-light.png").width()
        sheet = picture("clean-all.png")
        assert sheet.width() > 2 * picture("clean-long-text.png").width()
        assert sheet.pixelColor(3, 3).lightness() > 200
        assert no_dark or sheet.pixelColor(sheet.width() // 2 + 3, 3).lightness() < 60
        order = ", ".join(v for v in VARIANTS if not (v == "dark" and no_dark))
        assert f"clean-all.png: {order}\n" in output and "clean-light.png" not in output, output

        (folder / "my_widgets.py").write_text("from qgis.PyQt.QtWidgets import QWidget\nclass MyWidget(QWidget): pass\n")
        status, output = run("own_widget.ui", "states.py")
        assert status == 0, output
        names = {p.name for p in out.glob("first-state-*")} | {p.name for p in out.glob("second-*")}
        assert len(names) == 2 * (len(made) + 1) and (out / "own_widget-night-mapping.png").exists(), output
        assert picture("second-light.png").width() > picture("first-state-light.png").width()
        assert not Path((folder / "left behind.txt").read_text(encoding="utf-8")).exists()
        assert run("missing.ui")[0] == 2

        # The "offscreen" platform ignores the color scheme. A light picture named "dark" would hide faults.
        status, output = run("other", "clean.ui", command=("--render-child", "dark"),
                             QT_QPA_PLATFORM="offscreen", QGIS_CUSTOM_CONFIG_PATH=str(folder / "profile"))
        assert status == 0 and "no dark color scheme" in output and not (folder / "other").exists(), output


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--self-test"]:
        return self_test()
    if argv[:1] == ["--render-child"]:
        render_child(*argv[1:])
    parser = argparse.ArgumentParser(description="Check the forms (.ui files) of a QGIS plugin, and take pictures of them.")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("lint", help="check forms without QGIS")
    command.add_argument("paths", nargs="+", metavar="PATH", help="a form, or a folder with forms")
    command.add_argument("--lang", default="en", help="the language of the texts in the forms (default: en)")
    command = commands.add_parser("render", help="take pictures of windows, with QGIS's Python")
    command.add_argument("targets", nargs="+", metavar="TARGET", help="a form, or a Python file with pictures()")
    command.add_argument("--out", required=True, metavar="DIR", help="the folder for the pictures")
    command.add_argument("--no-long-text", action="store_true", help="for a plugin without translations")
    args = parser.parse_args(argv)
    if args.command == "render":
        return render(args.targets, args.out, not args.no_long_text)
    return lint(args.paths, args.lang.lower()[:2])


if __name__ == "__main__":
    sys.exit(main())
