# Map tools

## Base class

| The user | Base class | Signal |
|---|---|---|
| draws a point, a line, or a polygon | `QgsMapToolDigitizeFeature` | `digitizingCompleted(feature)` |
| clicks a point | `QgsMapToolEmitPoint` | `canvasClicked(point, button)` |
| picks a feature | `QgsMapToolIdentifyFeature` | `featureIdentified(feature)` |
| draws a rectangle | `QgsMapToolExtent` | `extentChanged(rectangle)` |
| does something else | `QgsMapTool` | |

`QgsMapToolDigitizeFeature` brings most of what a drawing tool needs:
snapping with the settings of the project, the snap marker, the preview, the
right-click that finishes, Backspace, Delete, Esc, and the geometry in the CRS
of the layer. It has no hint, no Enter key, and no topological editing. The
tool below adds them.

## A tool that draws

```python
class ServiceAreaTool(QgsMapToolDigitizeFeature):
    """Draws the service area of a bus stop, and adds it to the active layer."""

    HINT = (
        "Click the corners. Right-click or Enter: finish. "
        "Backspace: remove one. Esc: cancel."
    )

    def __init__(self, iface: QgisInterface, action: QAction) -> None:
        canvas = iface.mapCanvas()
        super().__init__(canvas, iface.cadDockWidget(), QgsMapToolCapture.CaptureMode.CapturePolygon)
        self._pan = iface.actionPan()
        self.setToolName("Service area")  # the title of the messages
        self.setAction(action)
        self.digitizingCompleted.connect(self._add)
        canvas.currentLayerChanged.connect(self._leave)  # deleteLater() ends this connection too

    def activate(self) -> None:
        super().activate()
        self.messageEmitted.emit(self.HINT)

    def deactivate(self) -> None:
        self.messageDiscarded.emit()
        super().deactivate()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish()
            event.ignore()  # tells the map that the tool used the key
        else:
            super().keyPressEvent(event)

    def _finish(self) -> None:
        """Do what a right-click does. The base class has no method for it."""
        viewport = self.canvas().viewport()
        position = QPointF(viewport.mapFromGlobal(QCursor.pos()))
        right = Qt.MouseButton.RightButton
        for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            click = QMouseEvent(
                kind, position, viewport.mapToGlobal(position), right, right, Qt.KeyboardModifier.NoModifier
            )
            QApplication.sendEvent(viewport, click)

    def _add(self, drawn: QgsFeature) -> None:
        """Add the area as one step that the user can undo."""
        layer = self.layer()  # the active layer
        area = QgsVectorLayerUtils.createFeature(layer, drawn.geometry())  # with default values
        layer.beginEditCommand("Add service area")
        if layer.addFeature(area):
            if QgsProject.instance().topologicalEditing():
                layer.addTopologicalPoints(area.geometry())  # new corners for the neighbors
            layer.endEditCommand()
            layer.triggerRepaint()
        else:
            layer.destroyEditCommand()
            text = f"The layer “{layer.name()}” does not take new features."
            self.messageEmitted.emit(text, Qgis.MessageLevel.Critical)

    def _leave(self) -> None:
        """Another layer is active. The points of the drawing are in the CRS of the old one."""
        if self.size():  # stopCapturing() also paints the new layer, at each click in the Layers panel
            self.stopCapturing()
        if self.isActive():
            self._pan.trigger()  # as QGIS does at the end of an edit tool
```

The plugin makes one tool, and keeps it. The user can then move the map with
Pan, come back, and finish the drawing:

```python
# in initGui(), after the action is made
self.draw_area.setCheckable(True)
self.iface.mapToolActionGroup().addAction(self.draw_area)
self.area_tool = ServiceAreaTool(self.iface, self.draw_area)
undo.callback(self.area_tool.deleteLater)
undo.callback(self.iface.mapCanvas().unsetMapTool, self.area_tool)
self.draw_area.triggered.connect(lambda: self.iface.mapCanvas().setMapTool(self.area_tool))
```

The tool works on the active layer, and QGIS refuses each click while that
layer is not in edit mode. If the tool is for one certain layer, connect the
action to this instead:

```python
def _start_drawing(self) -> None:
    """Draw on the layer “Service areas”. The user saves the edits, as in QGIS."""
    layer = QgsProject.instance().mapLayer(self.service_areas_id)  # None if the user removed it
    canvas = self.iface.mapCanvas()
    if layer and self.iface.setActiveLayer(layer) and (layer.isEditable() or layer.startEditing()):
        canvas.setMapTool(self.area_tool)
    else:
        self.draw_area.setChecked(False)  # the click has checked it,
        if canvas.mapTool() and canvas.mapTool().action():
            canvas.mapTool().action().setChecked(True)  # and unchecked the tool in use
        text = "Show the layer “Service areas” in the Layers panel, and make sure that you can edit it."
        self.iface.messageBar().pushWarning(TITLE, text)
```

This action turns the edit mode on itself. So it is enabled also when the
layer is not in edit mode.

Do not use `setLayer()` of the tool. It keeps its layer when the user picks
another one: the new points then have the wrong CRS, and QGIS crashes when
one of the layers is removed.

Snapping is off in a new project. If the points must snap, turn it on for the
map while the tool is active. The project keeps its settings:

```python
# in __init__(): each new layer puts the settings of the project back
QgsProject.instance().snappingConfigChanged.connect(self._snap)

# in activate(), after super().activate()
self._snap()

# in deactivate()
self.canvas().snappingUtils().setConfig(QgsProject.instance().snappingConfig())

def _snap(self) -> None:
    """Snap to the active layer, if the project does not snap."""
    if not self.isActive() or not self.layer():  # no layer: the project closes, and snapping crashes QGIS
        return
    if not QgsProject.instance().snappingConfig().enabled():
        config = QgsSnappingConfig(QgsProject.instance())  # the tolerance from the options of QGIS
        config.setEnabled(True)
        config.setMode(Qgis.SnappingMode.ActiveLayer)
        config.setTypeFlag(Qgis.SnappingType.Vertex | Qgis.SnappingType.Segment)
        self.canvas().snappingUtils().setConfig(config)
```

If the user must also enter attributes, let QGIS open the form of the layer
and add the feature. `values` is `{index of the field: value}`:

```python
added, area = iface.vectorLayerTools().addFeature(layer, values, geometry)
```

In a script, `cadDockWidget()` and `actionPan()` of `get_iface()` are only
mocks, and the tool does not start. Give it a real dock first:

```python
iface.cadDockWidget.return_value = QgsAdvancedDigitizingDockWidget(iface.mapCanvas())
```

A click in a script snaps only if the mouse was there before, for about 0.3 s:
QGIS builds the index of the points in the background.

## Rules for each tool

- **Button.** Its action is checkable. `setAction()` checks it while the
  tool is active. In the group `iface.mapToolActionGroup()`, a second click
  does not uncheck it.
- **Hint.** While the tool is active, a message shows its keys: send
  `messageEmitted` in `activate()` and `messageDiscarded` in
  `deactivate()`. QGIS connects both. A map of 700 pixels shows 85
  characters. QGIS cuts off the rest.
- **Keys.** Enter or a right-click finishes, Esc cancels, and Backspace or
  Delete removes the last point. In `keyPressEvent()`, `event.ignore()` marks
  a key as used. That is the reverse of normal Qt.
- **Another layer.** A tool that draws drops its drawing and goes back to Pan
  when the active layer changes, on `currentLayerChanged` of the map.
- **Undo.** Each change is one undo step. A change to many features, or one
  that is hard to undo, first shows a preview and asks.
- **CRS.** Clicks are in the CRS of the map. `toLayerCoordinates(layer, point)`
  of the tool converts a point.
- **End.** `deactivate()` removes the rubber bands and markers that the tool
  made. A drawing of `QgsMapToolDigitizeFeature` stays while another tool is
  active, as in QGIS. `unload()` removes the tool.

A tool with `QgsMapTool` as its base class also needs these:

- **Cursor:** `setCursor(QgsApplication.getThemeCursor(QgsApplication.Cursor.CapturePoint))`.
- **Snapping:** `event.snapPoint()` gives the point with the snapping settings
  of the project. In `canvasMoveEvent()`, pass `event.mapPointMatch()` to
  `setMatch()` of a `QgsSnapIndicator(canvas)`. That is the marker of QGIS.
- **Preview:** a `QgsRubberBand` with the colors that the user chose in QGIS:
  `QgsMapToolEdit.digitizingStrokeColor()`, `digitizingFillColor()`, and
  `digitizingStrokeWidth()`.
