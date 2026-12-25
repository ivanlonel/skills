# Attribute forms

QGIS builds the form of a layer, opens it when the user adds or edits a
feature, and shows a failed check next to its field. The plugin only
configures it.

## Configuration

```python
def set_up_form(layer: QgsVectorLayer) -> None:
    """Configure the form of a layer with bus stops."""
    index = layer.fields().indexOf
    expression = QgsFieldConstraints.Constraint.ConstraintExpression
    hard = QgsFieldConstraints.ConstraintStrength.ConstraintStrengthHard

    layer.setFieldAlias(index("title"), "Name")
    layer.setConstraintExpression(index("title"), "trim(title) <> ''", "Enter a name.")
    layer.setFieldConstraint(index("title"), expression, hard)

    layer.setFieldAlias(index("platform_m"), "Length of the platform (5–60 m)")
    layer.setConstraintExpression(
        index("platform_m"),
        "platform_m IS NULL OR platform_m BETWEEN 5 AND 60",
        "Enter a length from 5 to 60 m, or leave the field empty.",
    )
    layer.setFieldConstraint(index("platform_m"), expression, hard)

    layer.setFieldAlias(index("shelter"), "Shelter")
    choices = [{"None": "none"}, {"Roof": "roof"}, {"Closed cabin": "cabin"}]  # {text: stored value}
    layer.setEditorWidgetSetup(index("shelter"), QgsEditorWidgetSetup("ValueMap", {"map": choices}))

    layer.setFieldAlias(index("updated_on"), "Last change")
    layer.setDefaultValueDefinition(index("updated_on"), QgsDefaultValue("now()", True))  # True: on each change

    form = layer.editFormConfig()
    form.setReadOnly(index("updated_on"))
    form.setSuppress(Qgis.AttributeFormSuppression.Off)  # show the form for each new stop
    form.setLayout(Qgis.AttributeFormLayout.DragAndDrop)
    form.clearTabs()
    for title, names in (("Stop", ["title", "shelter", "platform_m"]), ("Record", ["updated_on"])):
        group = QgsAttributeEditorContainer(title, form.invisibleRootContainer())
        group.setType(Qgis.AttributeEditorContainerType.GroupBox)  # or Tab, for a long form
        for name in names:
            group.addChildElement(QgsAttributeEditorField(name, index(name), group))
        form.addTab(group)
    layer.setEditFormConfig(form)
```

- Each field has an alias, also `fid` and a field with the widget `Hidden`:
  the attribute table still shows them. The text rules of
  [SKILL.md](../SKILL.md) also apply to aliases and groups.
- An alias names the unit and the limits. QGIS shows the description of a
  failed check only while the mouse is on its ✘.
- Each constraint has a description that says what to enter. A hard
  constraint keeps OK disabled. A soft one (`ConstraintStrengthSoft`) only
  warns.
- `DragAndDrop` shows only the fields that you list. Without it, the form
  shows each field, one below the other. That is enough for a short form.
- A field that must have text needs an expression with `trim()`.
  `ConstraintNotNull` accepts an empty text.
- The limits of a number are a constraint, as above. Do not use `Min` and
  `Max` of the `Range` widget for them. If the stored value is 90 and `Max` is
  60, that widget shows 60, and saves it with the next change of another
  field.
- A list (`ValueMap`) shows a stored value that it does not know in
  parentheses, and keeps it.

## Where the configuration is

QGIS keeps it with the layer in the project, not in the data.

- Configure each layer that the plugin adds, before `addMapLayer()`.
- A layer that is already in the project can have a form that the user
  changed. Ask before you replace it.
- The developer can also design the form in QGIS, and save the style of the
  layer as a `.qml` file with only the parts Fields and Attribute Form. The
  plugin then needs one call:

  ```python
  parts = QgsMapLayer.StyleCategory.Fields | QgsMapLayer.StyleCategory.Forms
  message, loaded = layer.loadNamedStyle(path, False, parts)
  ```

## Where the checks do not work

Only OK in the window of the form waits for the hard constraints. A wrong
value can still get in from these:

- The attribute table, the field calculator, and code. The form view of the
  table says that the change will not be saved, but QGIS saves it.
- Pasted features. QGIS warns, but the user can paste them as they are.
- New features, if the user turned off their form in the options of QGIS.
  `setSuppress()` in the example prevents that.

Say so in the report. If a wrong value must never get in, the database needs
its own `CHECK` constraint.

## Pictures of the form

The form is a window of the plugin too. Give `render` a file like this:

```python
def pictures():
    """Yield the form that QGIS builds for a new stop."""
    fields = "field=title:string&field=shelter:string&field=platform_m:double&field=updated_on:date"
    layer = QgsVectorLayer(f"Point?crs=EPSG:3857&{fields}", "Bus stops", "memory")
    set_up_form(layer)
    layer.startEditing()  # if not, no field can change
    form = QgsAttributeDialog(layer, QgsVectorLayerUtils.createFeature(layer), False)
    form.setMode(QgsAttributeEditorContext.Mode.AddFeatureMode)
    yield "new_stop", form
```
