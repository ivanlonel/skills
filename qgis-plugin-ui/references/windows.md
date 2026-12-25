# Dialogs, docks, and lists

Read [forms.md](forms.md) too: each window has a form.

## Life of a window

- The parent of each dialog and each dock is `iface.mainWindow()`.
- Make a modal dialog new for each use. Show it, read the values, and delete
  it. If you do not delete it, its parent keeps it in memory until QGIS
  closes:

  ```python
  dialog = NewRouteDialog(iface.mainWindow())
  try:
      if dialog.exec():
          create_route(dialog.route())
  finally:
      dialog.deleteLater()
  ```

  Do not use `WA_DeleteOnClose` here: reading a field after `exec()` then
  raises an error.
- When a window closes, the focus goes back to where it was. A dialog with a
  parent does this by itself.
- Make a dock or a modeless window once, and delete it in `unload()`. If
  `initGui()` makes the dock, QGIS restores its place and size at each start.
  `setToggleVisibilityAction()` of a `QgsDockWidget` keeps a checkable
  command in step with the dock, also if the user closes the dock.
- A new dock with a table is only 250 pixels wide. After `addDockWidget()`,
  call `main_window.resizeDocks([dock], [400], Qt.Orientation.Horizontal)`.
- In the form of a dock, the top-level widget is the `QgsDockWidget`. It has
  one `QWidget` as its child, and that child has the layout. A form gives
  this layout no margins. That is right for a toolbar and a list that fill
  the dock. Around labels, fields, and buttons, set margins of 6.
- `QgsGui.enableAutoGeometryRestore(dialog, "my_plugin/new_route")` opens a
  dialog at the size that the user gave it. Call it in `__init__()`, after
  `setObjectName("my_plugin_new_route")`. If two open dialogs have the same
  name, QGIS mixes up their sizes, also if they belong to two plugins.

## Sections

Count the sections of the window:

| Sections | Use |
|---|---|
| One | One page with group boxes |
| Two or three | One page with group boxes, or tabs at the top |
| Four or more | A side list, as in the Properties windows of QGIS |

- One long page that scrolls is not a replacement for a side list.
- Tabs never hold other tabs. Icons are on all tabs, or on none. There is no
  wizard: steps go on one page, or in tabs.
- A `QStackedWidget` is only for the pages of a side list, and for options
  that change with a choice above them.

### Side list

`QgsOptionsDialogBase` gives the list, the splitter, and the memory for the
size and the last section. It finds the widgets by these names:

```text
QDialog  <your class>
└ QVBoxLayout
  ├ QSplitter  mOptionsSplitter        horizontal, childrenCollapsible = false
  │ ├ QFrame  (any name) → QVBoxLayout → QListWidget  mOptionsListWidget
  │ └ QFrame  mOptionsFrame → QVBoxLayout → QStackedWidget  mOptionsStackedWidget
  │                                         └ one QWidget with a layout for each section
  └ QDialogButtonBox  buttonBox
```

The class moves `buttonBox` below the pages. If a line stands next to the
button box, put both in a `QFrame` with the name `mButtonBoxFrame`. The class
then moves that frame.

The form connects `currentRowChanged(int)` of the list to
`setCurrentIndex(int)` of the stack. Each item of the list has a text and an
icon, because a narrow list shows only the icons. The class connects
`buttonBox` itself. Leave its connections out of the form: with them, your
`accept()` runs twice.

A line above the splitter takes half of the window, unless the
`QVBoxLayout` has `stretch="0,1"`.

```python
class RouteWindow(QgsOptionsDialogBase, FORM_CLASS):
    """Edits a bus route."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__("bus_routes/route_window", parent)  # key for the size and the section
        self.setupUi(self)
        self.initOptionsBase(False)
        self.restoreOptionsBaseUi("Edit Bus Route")  # the title
```

## Buttons

- The buttons of a dialog are in a `QDialogButtonBox`. A dialog that does
  something shows the verb: `button(StandardButton.Ok).setText("Create Route")`.
  A dialog with only settings keeps OK.
- Standard buttons are in the language of QGIS, and in English in the
  pictures of `render`. If the plugin has only one language, set the text of
  each standard button in Python.
- Keep harmful buttons apart from the others.

## Errors

- A control prevents an error where it can: a range, a list, a file filter.
  But a number field silently changes a stored value that is outside its range,
  and Save then writes the changed value. If old data can have such values, use
  a wide range, and show the error at the field.
- If a required field is empty, disable the main button. A line next to it
  says what is missing. The example dialog does this.
- If a check can only run when the user saves, keep the dialog open. Show the
  text at the field, and put the focus in the field. An error about several
  fields goes near the main button.
- Do not complain before the user typed something.
- Placeholder text is hard to read in Night Mapping. Put nothing in it that
  the user needs, and never use it in place of a label.

Give each such field a label of its own in the form, in the row below the
field and in the same column. The field then keeps its width:

```python
WARNING = '<img src=":/images/themes/default/mIconWarning.svg" width="16" height="16">'

def accept(self) -> None:
    """Close if all is right. If not, say at each field what is wrong."""
    problems = self._problems()  # {field: text}, in the order of the form
    for field, label in self._error_labels.items():
        text = problems.get(field, "")
        label.setText(f"{WARNING} {html.escape(text)}" if text else "")
        label.setVisible(bool(text))
        field.setAccessibleDescription(text)
    if problems:
        self._go_to(next(iter(problems)))
        return
    super().accept()

def _go_to(self, field: QWidget) -> None:
    """Open the section of the field, and put the cursor in the field."""
    stack = self.mOptionsStackedWidget
    page = next(i for i in range(stack.count()) if stack.widget(i).isAncestorOf(field))
    self.mOptionsListWidget.setCurrentRow(page)
    field.setFocus()
    if field.focusPolicy() == Qt.FocusPolicy.NoFocus:  # such as QgsFileWidget
        self.focusNextChild()  # the text field inside
```

## Questions

Ask only before an action that the user cannot undo. Name the object and the
result. The button says the verb, and Cancel is the default:

```python
box = QMessageBox(QMessageBox.Icon.Warning, "Delete Route", f"Delete the route “{name}”?", parent=self)
box.setInformativeText("You cannot undo this. The 12 stops stay in the layer.")
delete = box.addButton("Delete Route", QMessageBox.ButtonRole.DestructiveRole)
box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
box.exec()
confirmed = box.clickedButton() == delete
box.deleteLater()
```

## Read-only windows

- Open the window, and say why the user cannot change it.
- Hide the buttons that change something. The only button left is Close.
- The user can still read each value in each theme, and select and copy text.
  Lock a date again after each new value, or its clear button comes back:

```python
def lock(field: QWidget) -> None:
    """Make a field read-only."""
    if isinstance(field, QgsFileWidget):  # its own setReadOnly() makes the text gray
        field.setFileWidgetButtonVisible(False)
        field.lineEdit().setReadOnly(True)
        field.lineEdit().setAcceptDrops(False)  # if not, a dropped file replaces the path
    elif isinstance(field, (QgsColorButton, QgsColorRampButton, QgsSymbolButton, QgsFontButton)):
        field.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # disabled, it is gray
        field.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    elif isinstance(field, QAbstractItemView):  # the user can still scroll and select
        # if its items have check marks, also remove their flag ItemIsUserCheckable
        field.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    elif isinstance(field, (QComboBox, QAbstractButton)) or not hasattr(field, "setReadOnly"):
        field.setEnabled(False)
        field.setStyleSheet(":disabled { color: palette(window-text); }")  # for Night Mapping
    else:
        field.setReadOnly(True)  # keep the arrows of a number: two themes hide it without them
```

## Lists and tables

- Use a model and a view. A `QTableWidget` is only for a small, simple table.
- A results list has a search field (`QgsFilterLineEdit`) above it, and a
  line with the count: "12 of 58 problems". `QSortFilterProxyModel` does the
  search. The count also says when nothing matches.
- An empty list says so, and says what to do next.
- Leave `alternatingRowColors` off. With it, the selected row is black on dark
  blue in the light theme of Windows 11.
- Sort by typed values, not by their text. If not, 10 comes before 9. Give
  the model a role with the value, and call `setSortRole()`.
- If a row belongs to the map, the user selects it to see it there. On
  `selectionChanged`, call `canvas.zoomToFeatureIds(layer, [fid])` and
  `canvas.flashFeatureIds(layer, [fid])`. Do the same on `activated`: Enter or
  a double-click brings the user back to a row that is already selected. The
  map moves only when the user picks a row, not after a search or a refresh.
  `currentChanged` is the wrong signal: it also comes when Tab enters the
  list.
- For points, move the map, and zoom in only from far out.
  `zoomToFeatureIds()` goes by the nearest other point: it can zoom in to a
  few meters, and does not zoom out for the next row.

  ```python
  canvas.panToFeatureIds(layer, [fid])
  if canvas.scale() > 5000:
      canvas.zoomScale(5000)
  canvas.flashFeatureIds(layer, [fid])
  ```

- A refresh keeps the selected row and the scroll position. Find the row by
  an ID that stays the same, not by its position:

  ```python
  def refresh(self, stops: list[Stop]) -> None:
      """Show new stops. Keep the selected stop and the scroll position."""
      chosen = self.tbl_stops.currentIndex().data(StopModel.ID)
      bar = self.tbl_stops.verticalScrollBar()
      position = bar.value()
      self._model.set_stops(stops)  # beginResetModel(), then endResetModel()
      if chosen is not None:
          first = self._shown.index(0, 0)
          for index in self._shown.match(first, StopModel.ID, chosen, 1, Qt.MatchFlag.MatchExactly):
              with QSignalBlocker(self.tbl_stops.selectionModel()):  # the map stays where it is
                  self.tbl_stops.setCurrentIndex(index)
      bar.setValue(position)
  ```

- An important command is never only in a context menu.
- If the user edits in a cell, Enter saves the value, Esc keeps the old one,
  and a wrong value is not accepted.
