# Commands, docks, and `unload()`

## Commands

- One command is one `QAction`. The menu, the toolbar, and the shortcut
  share it. Its parent is `iface.mainWindow()`.
- The command goes in the menu where its user looks for it:

  | Menu | Add | Remove |
  |---|---|---|
  | Vector, Raster, Database, Web, Mesh, Processing | `iface.addPluginToVectorMenu()` and so on | `iface.removePluginVectorMenu()` and so on |
  | Plugins, if no other menu fits | `iface.addPluginToMenu()` | `iface.removePluginMenu()` |
  | Help, for the help of the plugin | `iface.pluginHelpMenu().addAction()` | `iface.pluginHelpMenu().removeAction()` |

- A plugin with several commands gets a toolbar of its own. A single command
  goes in a toolbar of QGIS: `iface.addToolBarIcon()`,
  `iface.addVectorToolBarIcon()`, and so on.
- `iface.registerMainWindowAction(action, "")` lets the user choose a key in
  Settings > Keyboard Shortcuts. Do this for each action.
- Set a default key only if the request asks for one. If two commands have
  the same key, neither of them runs. So look first at the keys in use:

  ```python
  key = "Ctrl+Alt+R"
  others = iface.mainWindow().findChildren(QAction)
  # after a reload of the plugin, its old action still exists for a moment
  used = {other.shortcut().toString() for other in others if other.objectName() != action.objectName()}
  iface.registerMainWindowAction(action, "" if key in used else key)
  ```

- An action is enabled only while it can run. Check that again on
  `iface.currentLayerChanged`, and on each signal of the layer that matters:
  `selectionChanged`, or `editingStarted` and `editingStopped`.
- A menu hides the tooltips of its items, and so the reason why an item is
  disabled. Turn them on:

  ```python
  for menu in action.associatedObjects():
      if isinstance(menu, QMenu):
          menu.setToolTipsVisible(True)
  ```

## Add and remove

If `initGui()` raises an error, QGIS drops the plugin and does not call
`unload()`. So each addition notes its own removal at once. `ExitStack` from
the standard library keeps the notes, and carries them out in reverse order.
If the plugin already has another way that works, keep it, and add your
removals there.

```python
from contextlib import ExitStack

TITLE = "Bus Routes"


class BusRoutesPlugin:
    """Adds Bus Routes to QGIS."""

    def __init__(self, iface: QgisInterface) -> None:
        self.iface = iface
        self._undo = ExitStack()

    def initGui(self) -> None:
        """Add the interface. If a line fails, remove what the lines before it added."""
        with ExitStack() as undo:
            self.toolbar = self.iface.addToolBar(TITLE)
            undo.callback(self.toolbar.deleteLater)
            self.toolbar.setObjectName("bus_routes_toolbar")  # QGIS sets no name
            self.new_route = self._add_command(undo, "new_route", "mActionAddPolyline.svg", "New Bus Route…")
            self.new_route.triggered.connect(self._ask_for_route)

            self.dock = StopsDock(self.iface.mapCanvas(), self.iface.mainWindow())
            undo.callback(self.dock.deleteLater)
            self.dock.setObjectName("bus_routes_stops")
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
            undo.callback(self.iface.removeDockWidget, self.dock)

            project = QgsProject.instance()
            project.layersRemoved.connect(self._update)
            undo.callback(project.layersRemoved.disconnect, self._update)

            self._undo = undo.pop_all()  # all went well: keep the notes for unload()

    def unload(self) -> None:
        """Remove everything that initGui() added."""
        self._undo.close()

    def _add_command(self, undo: ExitStack, name: str, icon: str, text: str) -> QAction:
        """Add a command to the menu, the toolbar, and the list of shortcuts."""
        action = QAction(QgsApplication.getThemeIcon(icon), text, self.iface.mainWindow())
        undo.callback(action.deleteLater)
        action.setObjectName(f"bus_routes_{name}")
        self.iface.addPluginToVectorMenu(TITLE, action)
        undo.callback(self.iface.removePluginVectorMenu, TITLE, action)
        self.toolbar.addAction(action)
        self.iface.registerMainWindowAction(action, "")
        undo.callback(self.iface.unregisterMainWindowAction, action)
        return action
```

| Added | Removed with |
|---|---|
| Action | The remove method of its menu and of its QGIS toolbar, `iface.unregisterMainWindowAction(action)`, `action.deleteLater()` |
| Toolbar | `toolbar.deleteLater()` |
| Dock | `iface.removeDockWidget(dock)`, `dock.deleteLater()` |
| Page in Options, Project Properties, or Layer Properties | The unregister method, see [settings-pages.md](settings-pages.md) |
| Processing provider | `QgsApplication.processingRegistry().removeProvider(provider)`. This also deletes it |
| Map tool | `canvas.unsetMapTool(tool)`, `tool.deleteLater()` |
| Slot on a signal of QGIS, the project, or a layer | `signal.disconnect(slot)` |
| Running task | `task.cancel()`, see [background-work.md](background-work.md) |
| Private layer | `QgsProject.instance().removeMapLayer(layer_id)` |
| Message with a button of the plugin | `iface.messageBar().popWidget(item)` |

The remove methods of `iface` take a thing out of the window, but the object
stays in memory. That is why `deleteLater()` is there too.

A layer or a message can be gone before `unload()` runs: the user closed it.
Using it then raises an error. Keep the ID of a layer, not the layer. For a
message, ask `sip.isdeleted(item)` first (`from qgis.PyQt import sip`).

## Check the wiring

Start and unload the plugin in a script. Nothing may stay in the main window:

```python
iface = get_iface()  # from qgis.testing.mocked
main = iface.mainWindow()
for name in ("addToolBar", "addDockWidget"):  # only mocks in get_iface()
    setattr(iface, name, getattr(main, name))
before = set(main.children())
plugin = classFactory(iface)
plugin.initGui()
plugin.unload()
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)  # deleteLater() works only now
print("Left behind:", [thing.objectName() or thing for thing in main.children() if thing not in before])
```

The script does not see menus, pages, signals, tasks, and layers. Compare those
with the table above.
