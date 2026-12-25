---
name: qgis-plugin-ui
description: >-
  Use when building, changing, or reviewing the user interface of a QGIS
  plugin (QGIS 4.4+, PyQt6): dialogs, dock widgets, Qt Designer .ui files,
  menus, toolbars, shortcuts, Options, Project Properties or Layer
  Properties pages, map tools, attribute forms, names and help of Processing
  algorithms, messages, progress. Also use when a plugin window is
  unreadable in a dark theme, a .ui file does not load, or buttons or docks
  stay after a plugin is unloaded.
license: MIT
compatibility: >-
  scripts/check_ui.py needs Python 3.9 or later. Its pictures need the
  Python of QGIS 4.4 or later.
---

# QGIS plugin UI

A QGIS user takes the interface of a good plugin for a part of QGIS: the
same widgets, in the same places, with the same words, readable in each QGIS
theme. This skill has the rules, a checker, and an example. It is for
plugins that use Qt 6 through `qgis.PyQt` (QGIS 4.4 or later).

It does not cover Qt Quick, PySide, programs outside QGIS, the move from
QGIS 3 to 4, `.ts` files, packaging, and publishing. If the repository is
QGIS itself, stop and tell the user. The QGIS project does not accept
contributions that an AI helped to write.

## Commands

`<skill>` is the folder of this file. Start both commands in the root of the
plugin's repository.

```text
python3 <skill>/scripts/check_ui.py lint PATH... [--lang en]
<qgis-python> <skill>/scripts/check_ui.py render TARGET... --out DIR
```

`lint` checks forms (`.ui` files). `render` takes a picture of each target
in each theme of QGIS, and one with longer texts, without showing a window.
`NAME-all.png` has them side by side. If the plugin has no translations, add
`--no-long-text`. `<qgis-python>` is the Python that can import `qgis.core`:

- Windows: `bin\python-qgis.bat` in the QGIS folder. Use `python` for
  `lint` if `python3` is not found.
- Linux: the `python3` of the system or environment that has QGIS.
- macOS: `Contents/MacOS/python` in the QGIS app (not tried).

## Precedence

1. **Hard rules** (marked **[hard]**) apply in each repository.
2. **The request** comes next, and then **repository conventions**: an
   explicit rule, or the pattern of most existing forms and commands. If the
   plugin supports a QGIS version below 4.4, its compatibility rules win.
   Report each rule that you could not follow.
3. **Defaults** are all other rules, here and in the reference files. Where
   they differ from the QGIS Human Interface Guidelines, follow this skill.

## Hard rules

They apply to what you write or change. If existing code breaks one, report
it. Fix it only if the request covers it.

1. **[hard]** Each form loads in QGIS and opens in Qt Designer.
2. **[hard]** Object names are unique in a form, and hide no Qt method
   (`layout`, `close`, `result`). Each action, menu, toolbar, dock, dialog,
   and settings page has a unique object name that starts with the plugin's
   name. QGIS saves its position, size, or shortcut under that name.
3. **[hard]** `unload()` removes everything that the plugin added to QGIS,
   disconnects its signals, and calls `deleteLater()` on objects that would
   stay in memory.
4. **[hard]** Only the main thread touches widgets. QGIS stays responsive
   during long work.
5. **[hard]** The user's data is safe. An action that cannot be undone asks
   first. A failed operation keeps what the user typed. `unload()` removes
   only the layers that the plugin made for its own use.
6. **[hard]** Text is readable and complete in each QGIS theme. The plugin
   sets no fixed color.
7. **[hard]** Esc and the window's close button do the same as Cancel. The
   keyboard reaches each control, and leaves it again.

## Safety

- Never start the QGIS application (`qgis`, `qgis-bin`, `qgis.bat`) for a
  check. On Windows, a start with a new profile can overwrite the password
  that protects the user's stored logins. `<qgis-python>` does all checks.
- Before a script of your own imports `qgis`, set the environment variables
  `QGIS_CUSTOM_CONFIG_PATH` and `TMPDIR` to a new temporary folder, and delete
  it at the end. Without them, the script writes into the user's folders, and
  `qgis.testing` leaves a profile behind each time. Then call `start_app()`
  from `qgis.testing` before anything else. Without it, QGIS writes a database
  into the current folder. `render` does all this itself.
- Install nothing in QGIS's Python.
- If a QGIS is open, ask the user before you reload the plugin or change the
  project in it.
- Import Qt from `qgis.PyQt`, not from `PyQt6`.
- Some packages of QGIS 4.4 have Qt 6.8. Read `qVersion()` before you use a
  newer part of Qt.
- Look up an API in this order: the installed QGIS (`help()` in
  `<qgis-python>`), the PyQGIS documentation, the Qt documentation.

## Workflow

If the request is to review an interface, follow [Review](#review) instead.

### 1. Read the repository

Read its instructions, its `metadata.txt`, its forms, and its Python code
for the interface. Record these items: minimum QGIS version, how it loads
forms, how it names widgets, language of the texts, translations, tests, and
widgets that you can use again.

**Done when:** each item has a value, or "none".

If the request is a small change to an existing form (a text, one widget,
one property), read [references/forms.md](references/forms.md), and continue
with step 4. Change only that element. The rest of the file stays as it is,
and so does the size of the window.

### 2. Choose the surface

| The user wants to | Surface |
|---|---|
| Choose inputs, run, and get outputs | Processing algorithm. QGIS builds its dialog |
| Edit the attributes of one feature | The layer's own attribute form. A dialog of the plugin only if one step changes several layers, or if a check does not fit in a constraint |
| Configure the plugin for a user, a project, or a layer | Page in Options, Project Properties, or Layer Properties |
| Click or draw on the map | Map tool |
| Work with the map and a panel side by side | Dock |
| Answer a short, separate question | Dialog |
| Learn a result | Message bar |
| Find things in the search box at the bottom left | Locator filter (`QgsLocatorFilter`) |
| Open data from the Browser panel | Browser item (`QgsDataItemProvider`) |
| Put something on a print layout | Layout item (`QgsLayoutItem`) |

**If the surface is a Processing algorithm, propose it, and end your turn.**
Do this also if the user asked for a window. Tell the user what they get:
QGIS builds the window, and the tool also works in the Processing Toolbox,
in models, and as a batch. Write code after the user answers. Do not ask,
and build the plugin's own dialog, in two cases:

- The user must see or change something while they choose, such as a preview
  or a table to edit.
- The command changes the project and makes no data.

Then read each file that [Reference files](#reference-files) names for the
surface. For the last three surfaces, this skill has no file.

**Done when:** the surface has a name, the user accepted a Processing
algorithm if you proposed one, and its files are read.

### 3. Plan

Name the purpose, the main action, the fields, and the states: empty,
loading, invalid, busy, done, partly done, failed, read-only. Ask only about
decisions that block the work.

**Done when:** each state that can occur has something that the user sees.

### 4. Build

Work in this order, and make the smallest complete change:

1. **The form.** Each dialog, dock, and page gets a `.ui` file with all its
   static elements. The developer changes them there, in Qt Designer.
2. **The class** that loads the form. It holds only what depends on values
   at run time.
3. **The wiring** in `initGui()`.
4. **`unload()`**, which reverses the wiring.

Fix only what the request covers. List other problems in the report. Add GUI
tests only if the repository already has some.

**Done when:** each window, dock, and page that you built has a `.ui` file,
the request is covered, and nothing else changed.

### 5. Check

Do all five, also after a small change. Leave one out only if it cannot run,
for example because QGIS is not installed.

1. Run `lint` on each form that you made or changed. Correct each error.
   Correct each warning, or keep it for a reason that you can name.
2. Run `render` on the same forms. Some states exist only at run time: an
   error, a running task, filled lists, read-only. For these, write a Python
   file outside the repository with a generator `pictures()` that yields
   `(name, widget)`, and give that file to `render`. Files in one command
   share the QGIS project: the layers of the first are there for the next.
3. Open each `NAME-all.png`: light, dark, Night Mapping, Blend of Gray, and
   longer texts. Is all text readable and complete? Is the purpose clear in
   three seconds? Is the main action obvious? Can a control go away?
4. Use each window in a script, with `QTest`: the main action, Cancel, Esc,
   and Tab through all controls. Set `QT_QPA_PLATFORM=offscreen` for it: the
   window then gets the focus, and nothing appears on the screen. This mode
   has no fonts, so take pictures only with `render`. `keyClicks()` types only
   ASCII: with another letter, the process ends without a message. If you
   changed the wiring, also start and unload the plugin, as
   [plugin-wiring.md](references/plugin-wiring.md) shows.
   `qgis.testing.mocked.get_iface()` gives a stand-in for `iface` with a real
   map and main window. All else in it is a `Mock`, also the message bar.
   Then run the repository's tests.
5. Read the rules of this file and of the reference files that you used once
   more, one after the other. Correct each place that breaks a rule.

**Done when:** `lint` prints no error, you opened a picture of each state in
each theme, you compared each rule with the result, and each problem is
corrected or in the report.

### 6. Report

Tell the user:

1. what changed
2. what you checked, and the folder with the pictures that you opened
3. what you could not check, and why
4. which other problems you saw, the worst first

**Done when:** the report has all four parts.

## Review

Change no file of the plugin. Read the reference file of each surface that
the plugin has. Then do the checks of [step 5](#5-check), with the filled,
busy, and failed states too: the forms alone do not show their faults. Sort
the findings, and put the one with the most harm first in each group:

- **Critical:** it breaks a hard rule.
- **Warning:** it breaks another rule.
- **Opportunity:** there is a better way.

Each finding has the file and line, what the user sees, and the fix. Report a
critical finding only if you saw it happen or can show the line that causes
it. End with what you could not check, and why.

**Done when:** you opened a picture of each state in each theme, and compared
each rule of this file and of the reference files with each surface, one
after the other.

## Text

| Element | English text | Example |
|---|---|---|
| Titles of windows, groups, and tabs, column headers, buttons, menu items, items of a combo box | Title case | Create Route |
| Labels, checkboxes, radio buttons, tooltips, messages, descriptions | Sentence case | Layer with the bus stops |

- In title case, articles, conjunctions, and prepositions of up to four
  letters stay in lowercase, except as the first or last word.
- In other languages, use sentence case everywhere, unless the repository
  differs. Give `lint` the language: `--lang pt`.
- A label or a title has no colon at the end. One exception: a label that
  has its value in a second label next to it.
- A button or menu item that opens a dialog ends in `…` (one character).
- Use the user's words, not the words of the code. One thing has the same
  name and the same icon everywhere.
- If the repository has translations, all text goes through them: whole
  sentences with placeholders, plural forms, `notr="true"` on codes, and
  dates and numbers through `QLocale`. Leave the `.ts` files alone.
- If the repository has no translations, add none. Write plain strings,
  without `tr()`.

## Behavior

- A window has one main action. Its button says the verb.
- Defaults are sensible, and options are few. Advanced options are apart.
- Each state that can occur is visible. An empty state says what to do next.
  A failure says what to correct, and offers to try again.
- A disabled control says why, in its tooltip or in a line next to it, if
  the reason is not obvious. The main button of a window needs the line.
- Color is never the only sign. A tooltip never replaces a label. Nothing is
  available only on hover.
- Icons come from the QGIS theme (`QgsApplication.getThemeIcon()`), and hold
  no text. A button with only an icon is for toolbars and small helpers (add,
  remove, refresh). It has a tooltip, and its name in the `text` property.
- The `buddy` of each field label is its field. The tab order is the reading
  order. Access keys (`&`) appear only if the repository uses them.
- No widget is there only for decoration.

## Reference files

Read each file only when its condition is true.

| File | Read it when |
|---|---|
| [references/forms.md](references/forms.md) | You make or change a `.ui` file, or the class that loads it |
| [references/windows.md](references/windows.md) | You build or change a dialog, a dock, a list, a table, or a field that can have an error |
| [references/plugin-wiring.md](references/plugin-wiring.md) | You change `initGui()` or `unload()`, or add a command, a toolbar, or a dock |
| [references/settings-pages.md](references/settings-pages.md) | The plugin gets a setting, or stores one |
| [references/background-work.md](references/background-work.md) | Something can take longer than a second, or the user gets a message |
| [references/map-tools.md](references/map-tools.md) | The user clicks or draws on the map |
| [references/attribute-forms.md](references/attribute-forms.md) | The user edits the attributes of a layer |
| [references/processing-dialogs.md](references/processing-dialogs.md) | The plugin has, or gets, a Processing algorithm |
