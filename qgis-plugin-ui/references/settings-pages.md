# Settings pages

A QGIS user looks for settings in the windows of QGIS. So the plugin has no
settings window of its own:

| Page in | Settings of | Class of the page | Class of the factory | Add and remove (`iface`) | Stored with | Opened with (`iface`) |
|---|---|---|---|---|---|---|
| Options | the user, in all projects | `QgsOptionsPageWidget` | `QgsOptionsWidgetFactory` | `registerOptionsWidgetFactory()`, `unregisterOptionsWidgetFactory()` | `QgsSettings` | `showOptionsDialog(iface.mainWindow(), TITLE)` |
| Project Properties | a project | `QgsOptionsPageWidget` | `QgsOptionsWidgetFactory` | `registerProjectPropertiesWidgetFactory()`, `unregisterProjectPropertiesWidgetFactory()` | `QgsProject.writeEntry()` | `showProjectPropertiesDialog(TITLE)` |
| Layer Properties | a layer | `QgsMapLayerConfigWidget` | `QgsMapLayerConfigWidgetFactory` | `registerMapLayerConfigWidgetFactory()`, `unregisterMapLayerConfigWidgetFactory()` | `layer.setCustomProperty()` | `showLayerProperties(layer, TITLE)` |

- Each page is a `.ui` form. Its top-level widget is a `QWidget` whose layout
  has no margins, because QGIS adds its own.
- The object name of the page is the title of its factory. QGIS finds the
  page by the title in one window, and by the object name in the others.
- Order the settings by what the user wants to do, not by how the code is
  built.
- Where the plugin needs a setting that is missing, it opens the page.
- On OK, QGIS calls `apply()` of each page, also if the user did not look at
  it. If the page shows a default, save the value only if the user changed it.
  If not, that default stays, even when a new version of the plugin has a
  better one.

## A page in Options

A page in Project Properties is the same, with another storage.

```python
TITLE = "Bus Routes"  # title of the factory, and object name of the page
FOLDER = "bus_routes/timetable_folder"
FORM_CLASS, _ = uic.loadUiType(Path(__file__).with_suffix(".ui"))


class OptionsPage(QgsOptionsPageWidget, FORM_CLASS):
    """The page of the plugin in Options."""

    wdg_folder: QgsFileWidget
    lbl_folder_error: QLabel

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setupUi(self)
        self.setObjectName(TITLE)
        self.lbl_folder_error.hide()
        self.wdg_folder.setFilePath(QgsSettings().value(FOLDER, "", type=str))

    def isValid(self) -> bool:
        """QGIS calls this on OK. If it is False, QGIS shows this page and saves nothing."""
        folder = self.wdg_folder.filePath()
        missing = bool(folder) and not Path(folder).is_dir()
        self.lbl_folder_error.setText("This folder does not exist." if missing else "")
        self.lbl_folder_error.setVisible(missing)
        return not missing

    def apply(self) -> None:
        """QGIS calls this to save the page."""
        QgsSettings().setValue(FOLDER, self.wdg_folder.filePath())


class OptionsPageFactory(QgsOptionsWidgetFactory):
    """Makes the page. A narrow list of pages shows only the icon."""

    def __init__(self) -> None:
        super().__init__(TITLE, QgsApplication.getThemeIcon("mActionAddPolyline.svg"))

    def createWidget(self, parent: QWidget | None = None) -> OptionsPage:
        """QGIS calls this each time the window opens."""
        return OptionsPage(parent)
```

## A page in Layer Properties

Layer Properties does not call `isValid()`, and saves what is there. Use
controls that accept only correct values: a list, a range, or a text field
with a `QRegularExpressionValidator`. Its pattern must also fit an unfinished
text, as `[^\s/]*` does.

```python
class LayerPage(QgsMapLayerConfigWidget, FORM_CLASS):
    """The page of the plugin in Layer Properties."""

    def __init__(self, layer: QgsMapLayer, canvas: QgsMapCanvas | None, parent: QWidget | None) -> None:
        super().__init__(layer, canvas, parent)
        self.setupUi(self)
        self.setObjectName(TITLE)
        self.syncToLayer(layer)

    def syncToLayer(self, layer: QgsMapLayer) -> None:
        """Show the values of the layer. QGIS calls this when the layer gets another style."""
        self.txt_operator.setText(layer.customProperty("bus_routes/operator") or "")

    def apply(self) -> None:
        """QGIS calls this to save the page."""
        self.layer().setCustomProperty("bus_routes/operator", self.txt_operator.text().strip())


class LayerPageFactory(QgsMapLayerConfigWidgetFactory):
    """Makes the page for the layers with bus stops."""

    def __init__(self) -> None:
        super().__init__(TITLE, QgsApplication.getThemeIcon("mActionAddPolyline.svg"))

    def supportLayerPropertiesDialog(self) -> bool:
        """The setter with a similar name has no effect, so this method is needed."""
        return True

    def supportsLayer(self, layer: QgsMapLayer) -> bool:
        """Only these layers get the page."""
        return is_stop_layer(layer)

    def createWidget(self, layer, canvas, dockWidget=False, parent=None) -> LayerPage:
        """QGIS calls this each time the window opens."""
        return LayerPage(layer, canvas, parent)
```

## Stored values

Each key starts with the name of the plugin.

- **`QgsSettings`** gives back text after a restart: `False` becomes
  `'false'`, and Python takes that for true. Name the type:
  `QgsSettings().value("bus_routes/show_stops", True, type=bool)`.
- **`QgsProject`**: `readEntry("bus_routes", "season", "")` returns a pair, the
  value and whether it was there. Other types have methods of their own:
  `writeEntryBool()`, `readBoolEntry()`, `readNumEntry()`.
- **Layer:** QGIS keeps a custom property with the style of the layer. Another
  style, or a pasted one, changes or removes it. A value that must stay goes
  into the project, with the ID of the layer in its key:
  `writeEntry("bus_routes", f"operator/{layer.id()}", value)`. An empty text
  comes back as `None` when the project is opened again, also if you give
  `customProperty()` a default. If the plugin changes a property outside the
  page, it also calls `QgsProject.instance().setDirty(True)`. If not, QGIS
  closes the project without a question, and the change is lost.
- If the plugin uses `QgsSettingsTree.createPluginTreeNode()`, `unload()`
  calls `QgsSettingsTree.unregisterPluginTreeNode()`. If not, the plugin
  cannot load a second time.
