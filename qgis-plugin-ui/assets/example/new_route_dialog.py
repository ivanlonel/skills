"""The dialog "New Bus Route" of an example plugin.

The form holds each static element. The class holds only what depends on the
user's data. The dialog changes nothing: ask_for_route() returns the user's
choices, and another module of the plugin creates the route.

This plugin has no translations, so its texts are plain strings.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from qgis.core import Qgis, QgsApplication, QgsFieldProxyModel
from qgis.gui import (
    QgsColorButton,
    QgsFieldComboBox,
    QgsFileWidget,
    QgsGui,
    QgsMapLayerComboBox,
)
from qgis.PyQt import uic
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QWidget,
)

FORM_CLASS, _ = uic.loadUiType(Path(__file__).with_suffix(".ui"))


@dataclass(frozen=True)
class Route:
    """The user's choices for a new route."""

    name: str
    layer_id: str
    stop_field: str
    color: QColor
    timetable: str  # "" if the user chose no file


class NewRouteDialog(QDialog, FORM_CLASS):
    """Asks for the data of a new bus route."""

    # The widgets of the form that this class uses. If the form renames one,
    # check_ui.py reports the old name here.
    txt_name: QLineEdit
    cmb_layer: QgsMapLayerComboBox
    cmb_field: QgsFieldComboBox
    btn_color: QgsColorButton
    wdg_timetable: QgsFileWidget
    lbl_missing: QLabel
    button_box: QDialogButtonBox

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setupUi(self)
        self.setObjectName("bus_routes_new_route")  # QGIS files the size under this name
        QgsGui.enableAutoGeometryRestore(self, "bus_routes/new_route")  # reopens at the user's size

        # Not in the form, because a "filters" property stops it from loading.
        self.cmb_layer.setFilters(Qgis.LayerFilter.PointLayer)
        self.cmb_field.setFilters(QgsFieldProxyModel.Filter.String)

        colors = QgsApplication.colorSchemeRegistry()
        self.btn_color.setColor(colors.fetchRandomStyleColor())
        self._create = self.button_box.button(QDialogButtonBox.StandardButton.Ok)
        self._create.setText("Create Route")

        # Not layerChanged: it says None when the first layer arrives, or when
        # the user removes the chosen one and the box shows the next.
        self.cmb_layer.currentIndexChanged.connect(self._show_fields)
        self.txt_name.textChanged.connect(self._update)
        self.wdg_timetable.fileChanged.connect(self._update)
        self._show_fields()

    def route(self) -> Route:
        """Return the user's choices. They are complete once the main button is enabled."""
        return Route(
            name=self.txt_name.text().strip(),
            layer_id=self.cmb_layer.currentLayer().id(),
            stop_field=self.cmb_field.currentField(),
            color=self.btn_color.color(),
            timetable=self.wdg_timetable.filePath(),
        )

    def _show_fields(self) -> None:
        """Offer the fields of the chosen layer."""
        self.cmb_field.setLayer(self.cmb_layer.currentLayer())
        self._update()

    def _update(self) -> None:
        """Say what is missing. Enable the main button when nothing is."""
        missing = self._missing()
        self.lbl_missing.setText(missing)
        self._create.setEnabled(not missing)

    def _missing(self) -> str:
        """Return the next thing that the user must do, or ""."""
        if not self.txt_name.text().strip():
            return "Enter a name for the route"
        if self.cmb_layer.currentLayer() is None:
            return "Add a point layer with the bus stops to the project"
        if not self.cmb_field.currentField():
            return "Choose a layer that has a text field for the stop names"
        timetable = self.wdg_timetable.filePath()
        if timetable and not Path(timetable).is_file():
            return "Choose a timetable file that exists, or leave the field empty"
        return ""


def ask_for_route(parent: QWidget) -> Route | None:
    """Show the dialog. Return None if the user cancels. The parent is iface.mainWindow()."""
    dialog = NewRouteDialog(parent)
    try:
        return dialog.route() if dialog.exec() else None
    finally:
        dialog.deleteLater()  # or the parent keeps it in memory until QGIS closes
