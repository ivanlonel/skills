# Processing algorithms

QGIS builds the window of an algorithm from its parameters. The plugin gives
the names, the order, the help, and the checks.

## Names

- Names of algorithms, groups, parameters, and outputs are in sentence case.
- The name of an algorithm says the action and the object: "Snap stops to
  streets". The name of an output says the result: "Snapped stops".

## Parameters

- Inputs come first, then options, then outputs. Each parameter has a
  sensible default, if there is one.
- Use the most specific type. It gives the best control: a field of the
  layer, a distance with units, a file with a filter. Make your own widget only
  if no type fits.
- A distance that is linked to a layer (`"STOPS"` below) has the unit of that
  layer: 25 is 25 feet in a layer in feet. If the request names a unit, do not
  link it. Call `distance.setDefaultUnit(Qgis.DistanceUnit.Meters)`, and
  convert in the run with `QgsUnitTypes.fromUnitToUnitFactor()`.
- Rarely used parameters have the Advanced flag. QGIS puts them in a closed
  group at the end.
- The algorithm has a help text (`shortHelpString()`). A parameter gets its
  own (`setHelp()`) if its name does not say enough.

```python
def initAlgorithm(self, configuration: dict | None = None) -> None:
    """Tell QGIS what the window asks for."""
    point, line = Qgis.ProcessingSourceType.VectorPoint, Qgis.ProcessingSourceType.VectorLine
    self.addParameter(QgsProcessingParameterFeatureSource("STOPS", "Bus stops", [point]))
    self.addParameter(QgsProcessingParameterFeatureSource("STREETS", "Streets", [line]))

    distance = QgsProcessingParameterDistance("DISTANCE", "Largest distance", 25, "STOPS", minValue=0)
    distance.setHelp("A stop that is farther from each street stays where it is")
    self.addParameter(distance)
    self.addParameter(QgsProcessingParameterBoolean("COPY_NAME", "Copy the name of the street", False))
    self.addParameter(
        QgsProcessingParameterField("NAME_FIELD", "Field with the name", None, "STREETS", optional=True)
    )

    gap = QgsProcessingParameterDistance("GAP", "Gap to the street", 0, "STOPS", minValue=0)
    gap.setFlags(gap.flags() | Qgis.ProcessingParameterFlag.Advanced)
    self.addParameter(gap)
    self.addParameter(QgsProcessingParameterFeatureSink("OUTPUT", "Snapped stops", point))

def checkParameterValues(self, parameters: dict, context: QgsProcessingContext) -> tuple[bool, str]:
    """Find a wrong combination before the run. The text says what to do."""
    if self.parameterAsBoolean(parameters, "COPY_NAME", context):
        if not self.parameterAsString(parameters, "NAME_FIELD", context):
            return False, "Choose the field with the name, or turn off “Copy the name of the street”."
    return super().checkParameterValues(parameters, context)
```

## The run

- The run uses only `feedback`: `setProgress()` from 0 to 100, `pushInfo()`,
  `pushWarning()`. It opens no window, and uses no message bar and no `iface`,
  because it also runs without the QGIS interface.
- Each loop checks `feedback.isCanceled()`.
- An error that stops the run is a `QgsProcessingException` with a text for
  the user.
- A model does not call `checkParameterValues()`. If a combination gives a
  wrong result, check it at the start of `processAlgorithm()` too.

## In the plugin

- `metadata.txt` has `hasProcessingProvider=yes`. `initProcessing()` adds the
  provider, and `initGui()` calls it. QGIS then finds the algorithms also
  without its interface.
- A command opens the window like this:

  ```python
  dialog = processing.createAlgorithmDialog("bus_routes:snap_stops", {"STOPS": layer.id()})
  dialog.exec()  # do not use the dialog after this line: QGIS can delete it
  ```

  The second argument has the start values. Do not use
  `execAlgorithmDialog()`: it raises an error if the user told QGIS to close
  the window after a run.

## Pictures of the window

Give `render` a file like this. A linked distance has the unit `<unknown>` in
the picture, but not in QGIS. The help text is pale in dark themes, as in
each tool of QGIS.

```python
def pictures():
    """Yield the window that QGIS builds for the algorithm."""
    qgis.utils.iface = get_iface()  # from qgis.testing.mocked. Before the import of processing, which reads it
    import processing
    from processing.core.Processing import Processing

    Processing.initialize()
    provider = BusRoutesProvider()  # without this variable, Python deletes it
    QgsApplication.processingRegistry().addProvider(provider)
    QgsProject.instance().addMapLayer(QgsVectorLayer("Point?crs=EPSG:3857", "Bus stops", "memory"))
    yield "snap_stops", processing.createAlgorithmDialog("bus_routes:snap_stops")
```
