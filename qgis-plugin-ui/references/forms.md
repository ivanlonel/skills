# Forms

Rules for `.ui` files and for the Python class that loads them.

[../assets/example/](../assets/example/) is a complete dialog. Read
`new_route_dialog.ui` and `new_route_dialog.py` before you write a new form.
Take over their structure, not their subject.

## What goes where

The form holds each element that is always there. The developer changes it
in Qt Designer. Python adds only what depends on values at run time.

| In the form | In Python |
|---|---|
| Fields, labels, groups, tabs, pages, buttons, lists | Widgets whose number depends on the data |
| All fixed texts, tooltips, and icons | A text with a name or a number in it |
| Fixed items of a combo box | Items that come from the data |
| Ranges, units, defaults, file filters | The filter and the layer of a layer box or field box |
| Buddies and the tab order | The verb on the main button of a button box |
| A table or list view | Its model |

A widget of your own class goes in the form too: put it in
`<customwidgets>` with the module as `<header>`. A row that repeats gets its
own form.

## XML

- The order is: XML declaration, `<ui version="4.0">`, `<class>`, the
  top-level widget, `<customwidgets>`, `<tabstops>`, `<resources/>`,
  `<connections>`.
- In a new form, `<class>` equals the name of the top-level widget. In an
  existing form, never change `<class>`: translations depend on it.
- Write enums with their full name: `Qt::Orientation::Horizontal`.
- Each class that is not from Qt has one entry. `<container>1</container>`
  is for a class that holds other widgets:

  ```xml
  <customwidget>
   <class>QgsCollapsibleGroupBox</class>
   <extends>QGroupBox</extends>
   <header>qgis.gui</header>
   <container>1</container>
  </customwidget>
  ```

- Each spacer has an orientation and a `sizeHint`. Without the `sizeHint`,
  the form does not load:

  ```xml
  <spacer name="verticalSpacer">
   <property name="orientation">
    <enum>Qt::Orientation::Vertical</enum>
   </property>
   <property name="sizeHint" stdset="0">
    <size><width>20</width><height>0</height></size>
   </property>
  </spacer>
  ```

- An icon needs the line break after `<iconset>`. Without it, Qt drops the
  icon. `:/images/themes/default/` has the icons of QGIS. Any other path
  starts at the folder of the form:

  ```xml
  <property name="icon">
   <iconset>
    <normaloff>:/images/themes/default/mActionAdd.svg</normaloff>:/images/themes/default/mActionAdd.svg</iconset>
  </property>
  ```

## Layout

- A page of fields ends with a vertical spacer. Without it, the rows spread
  over the whole height.
- Each container that has child widgets has a layout. A tab widget, a stack,
  a splitter, and a scroll area have none. Their pages have one.
- Only the top-level widget has a `geometry`. No widget has a fixed size, a
  font size, or a style sheet. One exception: a style sheet on one named
  widget, with `palette(...)` colors, if no property does the job.
- Put rows of labels and fields in a `QGridLayout` with
  `columnstretch="0,1"`. A `QFormLayout` looks different on macOS.
- Put related fields in a group box with a title. A group box holds more
  than one widget. Two exceptions: a group that the user can check, and a
  QGIS widget with several controls.
- Put advanced options in a collapsed `QgsCollapsibleGroupBox` at the end. If
  they need more than one group, give them their own tab or section.
- Put a long form in a `QgsScrollArea` with `widgetResizable`. The button box
  stays outside.
- A dialog opens at 1000 × 580 pixels at most, and the user can resize it.

## Widgets

Use the QGIS widget if there is one. Each loads from a form:

| The user gives | Widget | `<extends>` |
|---|---|---|
| A layer, a field, a raster band | `QgsMapLayerComboBox`, `QgsFieldComboBox`, `QgsRasterBandComboBox` | `QComboBox` |
| A field or an expression | `QgsFieldExpressionWidget` | `QWidget` |
| A file or a folder | `QgsFileWidget` | `QWidget` |
| A CRS | `QgsProjectionSelectionWidget` | `QWidget` |
| An extent | `QgsExtentWidget` | `QWidget` |
| A number | `QgsSpinBox`, `QgsDoubleSpinBox` | `QSpinBox`, `QDoubleSpinBox` |
| A date, a time, or both | `QgsDateEdit`, `QgsTimeEdit`, `QgsDateTimeEdit` | `QDateTimeEdit` |
| A color, a color ramp, a symbol, a font | `QgsColorButton`, `QgsColorRampButton`, `QgsSymbolButton`, `QgsFontButton` | `QToolButton` |
| A scale, a range of scales, a unit | `QgsScaleWidget`, `QgsScaleRangeWidget`, `QgsUnitSelectionWidget` | `QWidget` |
| One feature of a layer | `QgsFeaturePickerWidget` | `QWidget` |
| A print layout, several choices | `QgsLayoutComboBox`, `QgsCheckableComboBox` | `QComboBox` |
| A stored login | `QgsAuthConfigSelect` | `QWidget` |
| A password | `QgsPasswordLineEdit` | `QLineEdit` |
| A search text | `QgsFilterLineEdit` with `showSearchIcon` | `QLineEdit` |
| Code | `QgsCodeEditorPython`, `QgsCodeEditorSQL`, … | `QAbstractScrollArea` |

These hold other widgets, or show something:

| Need | Widget | `<extends>` |
|---|---|---|
| A group that opens and closes | `QgsCollapsibleGroupBox` | `QGroupBox` |
| A page that scrolls | `QgsScrollArea` | `QScrollArea` |
| Tabs | `QTabWidget` | – |
| A dock | `QgsDockWidget` | `QDockWidget` |
| A table | `QgsTableView` | `QTableView` |
| Messages inside a window | `QgsMessageBar` | `QFrame` |

- Set the filters of a layer box or a field box in Python. As a property,
  `filters` stops the form from loading.
- Connect `currentIndexChanged` of a layer box, and read `currentLayer()`.
  The signal `layerChanged` can say `None` while the box shows a layer.
- A number that can be empty: give the spin box a `minimum` below the first
  valid value, and a `specialValueText` such as "Not set". At its minimum,
  the field is empty.
- A date that can be empty: set `allowNull`, and read `isNull()`. An empty
  date field shows today's date while it has the focus. If the user types that
  same date, QGIS sees no change, and the field is empty again afterwards.
  Connect `textEdited` of its `lineEdit()` to this:

  ```python
  def _set_typed_date(self, text: str) -> None:
      today = QDate.currentDate()
      shown = self.dte_opened.locale().toString(today, self.dte_opened.displayFormat())
      if self.dte_opened.isNull() and text == shown:
          self.dte_opened.setDate(today)
  ```

- Tab does not leave a table or a text field with several lines. Set
  `tabKeyNavigation` of the table to false, and `tabChangesFocus` of the text
  field to true.
- These do not load from a form. Make them in Python, and add them to a
  layout of the form: `QgsProviderConnectionComboBox`,
  `QgsDatabaseSchemaComboBox`, `QgsDatabaseTableComboBox`,
  `QgsAttributeForm`.

## Names

Follow the repository, and take from this table only a prefix that it
lacks. In a plugin without forms, use the table and snake case:

| Prefix | Widget | Prefix | Widget |
|---|---|---|---|
| `lbl_` | label | `dte_` | date or time |
| `btn_` | button | `lst_` | list |
| `cmb_` | combo box | `tbl_` | table |
| `chk_` | checkbox | `grp_` | group box |
| `rad_` | radio button | `tab_` | tab |
| `txt_` | text | `wdg_` | any other widget |
| `spn_` | number | `bar_` | progress bar |

Names that QGIS looks up keep the spelling of QGIS, such as
`mOptionsListWidget`.

## Connections

A form has at most these connections. All others are in Python.

| Sender | Signal | Slot |
|---|---|---|
| Button box | `accepted()` | `accept()` of the dialog |
| Button box | `rejected()` | `reject()` of the dialog |
| Checkbox | `toggled(bool)` | `setEnabled(bool)` |
| Side list | `currentRowChanged(int)` | `setCurrentIndex(int)` of the stack |

## The class

```python
FORM_CLASS, _ = uic.loadUiType(Path(__file__).with_suffix(".ui"))


class NewRouteDialog(QDialog, FORM_CLASS):
    """Asks for the data of a new bus route."""

    txt_name: QLineEdit  # one annotation for each widget that the class uses

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setupUi(self)
        self.setObjectName("bus_routes_new_route")  # unique in QGIS, not only in the form
```

- The first base class is the class of the top-level widget in the form.
- If you rename a widget, change the form and the annotation. `lint` finds an
  annotation that has no widget.
- The class collects input and shows results. The plugin's logic is in other
  modules, and knows no widget.
- A window reports with a return value or with a signal of its own, such as
  `routeCreated`. It does not call the code that opened it.

## Change an existing form

- Change only the lines of the request. Do not sort, reformat, or rename
  the rest, and keep short enum names (`Qt::Horizontal`).
- A new widget takes the naming, the layout, and the text style of the
  widgets around it. If the form has `<tabstops>`, add the widget there.
- Keep the `geometry` of the window. If the new widget does not fit, say so
  in the report.
