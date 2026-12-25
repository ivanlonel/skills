# Long work and messages

## Feedback

| Duration, with the user's largest data | What the user sees |
|---|---|
| Under 0.1 s | Nothing |
| Up to 1 s | The wait cursor: `with OverrideCursor(Qt.CursorShape.WaitCursor):`, from `qgis.utils` |
| Over 1 s | A `QgsTask` with progress from 0 to 100, and Cancel |

A bar without a percentage (`setRange(0, 0)`) is only for work of unknown
length. A `QThread` that works can stay.

## A task

The task knows nothing about the window:

```python
class MeasureRoutesTask(QgsTask):
    """Adds up the length of the bus routes."""

    def __init__(self, layer: QgsVectorLayer) -> None:
        # Silent: without it, QGIS shows a desktop message after each task of more than 5 seconds
        super().__init__("Measure bus routes", QgsTask.Flag.CanCancel | QgsTask.Flag.Silent)
        self._routes = QgsVectorLayerFeatureSource(layer)  # a copy for the other thread
        self._count = layer.featureCount()
        self.meters = 0.0
        self.error = ""

    def run(self) -> bool:
        """Runs in another thread. It uses no widget, no layer, and no project."""
        interval = sys.getswitchinterval()
        sys.setswitchinterval(0.0001)  # without it, QGIS stands still, see below
        try:
            for number, route in enumerate(self._routes.getFeatures(QgsFeatureRequest()), 1):
                if self.isCanceled():
                    return False
                self.meters += route.geometry().length()
                if self._count > 0:  # -1: the provider does not know it. It can also be too low
                    # whole numbers: at most 100 signals
                    self.setProgress(min(100, 100 * number // self._count))
        except Exception as error:  # QGIS passes on only False, without the reason
            self.error = str(error)
            return False
        finally:
            sys.setswitchinterval(interval)
        return True
```

The window starts it. All these methods run in the main thread:

```python
def _start(self) -> None:
    self._task = MeasureRoutesTask(self._layer)  # without a reference, the task never runs
    self._task.progressChanged.connect(self._show_progress)
    self._task.taskCompleted.connect(self._end)
    self._task.taskTerminated.connect(self._end)  # canceled or failed
    self._set_busy(True)  # disables Start, shows Cancel and the bar at 0
    QgsApplication.taskManager().addTask(self._task)

def _show_progress(self, percent: float) -> None:
    self.bar_progress.setValue(int(percent))

def _end(self) -> None:
    """Each way to end comes here."""
    task, self._task = self._task, None  # QGIS deletes the task after this
    self._set_busy(False)
    if task.error:
        self._show_failure(task.error)
    elif task.isCanceled():
        self.lbl_result.setText("Canceled")
    else:
        self.lbl_result.setText(f"{task.meters / 1000:.1f} km")

def cancel(self) -> None:
    if self._task is not None:
        self._task.cancel()

def shut_down(self) -> None:
    """For unload(): cancel, and wait until the other thread is done."""
    task = self._task  # cancel() can end a task at once, and _end() then forgets it
    if task is not None:
        task.cancel()
        task.waitForFinished(5000)
```

- Keep the lines with `switchinterval`. Python gives the main thread its turn
  only every 5 ms, and QGIS needs one for each call of a Python model and for
  each feature of a loop. Without these lines, one repaint of a table takes
  more than a second, and a loop over 2,000 features takes 16.
- If the user closes the window, call `cancel()`: in `done()` of a dialog, in
  `closeEvent()` of a dock.
- `unload()` calls `shut_down()` of each window that can have a task.

## Messages

| What happened | What the user gets |
|---|---|
| Success, or something to know | `iface.messageBar().pushSuccess(TITLE, text)` or `pushInfo()`. QGIS closes it after some seconds |
| Done in part | `pushWarning()`, with what was done and what was not: "55 of 58 stops moved. 3 have no position." |
| Failure | `pushCritical()`, with a next step |
| A decision is needed | A message box, see [windows.md](windows.md) |

- Give no duration. QGIS then keeps warnings and errors until the user closes
  them.
- A modal dialog covers the message bar of QGIS. While it is open, its
  messages go in a `QgsMessageBar` at the top of its form.
- The technical reason of a failure goes to the log. The message says it in
  the user's words, and has a button for the next step:

  ```python
  def show_failure(iface: QgisInterface, reason: str) -> None:
      """Say what failed, and offer the log."""
      QgsMessageLog.logMessage(reason, TITLE, Qgis.MessageLevel.Critical, notifyUser=False)
      item = QgsMessageBar.createMessage(TITLE, "The routes were not measured. The log has the reason.")
      button = QPushButton("Open Log")
      button.clicked.connect(iface.openMessageLog)
      item.layout().addWidget(button)
      iface.messageBar().pushWidget(item, Qgis.MessageLevel.Critical)
  ```
