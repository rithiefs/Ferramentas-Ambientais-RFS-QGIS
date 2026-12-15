"""Consulta municipal independente, com malha local IBGE 2024."""
import os
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)
from qgis.core import (
    QgsCoordinateTransform, QgsFeatureRequest, QgsFillSymbol, QgsGeometry,
    QgsPalLayerSettings, QgsProject, QgsUnitTypes, QgsSingleSymbolRenderer, QgsTextBufferSettings,
    QgsTextFormat, QgsVectorLayer, QgsVectorLayerSimpleLabeling,
)
from qgis.gui import QgsMapToolEmitPoint
from .selection import Marks
from .catalog import decorate, normalized
from .parana import at_root

TITLE = "Municípios do Paraná"
PATH = os.path.join(os.path.dirname(__file__), "data", "ibge", "PR_Municipios_2024.shp")


def municipal_layer(project):
    for layer in project.mapLayers().values():
        if (isinstance(layer, QgsVectorLayer) and layer.isValid() and
                layer.providerType() == "ogr" and not layer.subsetString() and
                os.path.normcase(os.path.realpath(layer.source().split("|")[0])) ==
                os.path.normcase(os.path.realpath(PATH))):
            return layer
    layer = QgsVectorLayer(PATH, TITLE + " • IBGE 2024", "ogr")
    if not layer.isValid() or layer.featureCount() != 399:
        raise RuntimeError("Malha municipal indisponível. Reinstale o complemento.")
    symbol = QgsFillSymbol.createSimple({
        "style":"no", "color":"255,255,255,0", "outline_color":"255,255,0,255",
        "outline_width":"0.5", "outline_width_unit":"MM", "outline_style":"solid"})
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    labels = QgsPalLayerSettings()
    labels.fieldName = "NM_MUN"
    labels.placement = QgsPalLayerSettings.Horizontal
    labels.centroidInside = True
    fmt = QgsTextFormat()
    fmt.setSize(9)
    fmt.setColor(QColor("#123a40"))
    halo = QgsTextBufferSettings()
    halo.setEnabled(True)
    halo.setSize(1.0)
    halo.setColor(QColor("white"))
    fmt.setBuffer(halo)
    labels.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(labels))
    layer.setLabelsEnabled(True)
    layer.setDisplayExpression('"NM_MUN"')
    return layer


def lookup(layer, point, crs):
    tr = QgsCoordinateTransform(crs, layer.crs(), QgsProject.instance())
    geom = QgsGeometry.fromPointXY(tr.transform(point))
    rect = geom.boundingBox().buffered(1e-8)
    return [f for f in layer.getFeatures(QgsFeatureRequest().setFilterRect(rect))
            if f.geometry().intersects(geom)]


class IdentifyCity(QgsMapToolEmitPoint):
    def __init__(self, iface):
        super().__init__(iface.mapCanvas())
        self.iface = iface
        self.setCursor(Qt.CrossCursor)
        self.canvasClicked.connect(self.clicked)

    def start(self, layer):
        self.reference = QgsVectorLayer(PATH, TITLE, "ogr")
        self.iface.mapCanvas().setMapTool(self)
        self.iface.messageBar().pushInfo(TITLE, "Clique no mapa para consultar. Esc ou botão direito para sair.")

    def stop(self):
        if self.iface.mapCanvas().mapTool() == self:
            self.iface.actionPan().trigger()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.stop()
        else:
            super().keyPressEvent(event)

    def clicked(self, point, button):
        if button != Qt.LeftButton:
            self.stop()
            return
        layer = self.reference
        if layer is None:
            self.stop()
            return
        canvas = self.iface.mapCanvas()
        bar = self.iface.messageBar()
        try:
            hits = lookup(layer, point, canvas.mapSettings().destinationCrs())
            if not hits:
                bar.pushInfo(TITLE, "Ponto fora da malha municipal do Paraná.")
                return
            names = " / ".join(f"{f['NM_MUN']} • IBGE {f['CD_MUN']}" for f in hits)
            bar.pushSuccess(TITLE, names)
            canvas.flashGeometries([f.geometry() for f in hits], layer.crs())
        except Exception as exc:
            bar.pushWarning(TITLE, str(exc))


class MunicipalDialog(QDialog):
    def __init__(self, iface, tool):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.tool = tool
        self.project = QgsProject.instance()
        self.layer = municipal_layer(self.project)
        self.setWindowTitle(TITLE)
        self.resize(875, 620)
        layout = QVBoxLayout(self)
        decorate(self, layout, TITLE, "IBGE    /    MALHA 2024    •    OFFLINE")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Pesquisar por município ou código IBGE…")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Município", "Código IBGE", "Região imediata"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionsMovable(False)
        self.tree.header().setMinimumSectionSize(95)
        self.tree.setColumnWidth(0, 290)
        self.tree.setColumnWidth(1, 150)
        self.tree.setStyleSheet("QHeaderView::section {border-right:2px solid #68978d} QTreeWidget::item {border-right:1px solid #b4cec8}")
        self.marks = Marks(self.tree, self.marked)
        layout.addWidget(self.marks)
        layout.addWidget(self.tree, 1)
        self.tree.blockSignals(True)
        self.rows = []
        request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
        request.setSubsetOfAttributes(["NM_MUN", "CD_MUN", "NM_RGI"], self.layer.fields())
        for f in self.layer.getFeatures(request):
            values = [str(f[k]) for k in ("NM_MUN","CD_MUN","NM_RGI")]
            row = QTreeWidgetItem(self.tree, values)
            row.setData(0, Qt.UserRole, f.id())
            self.marks.row(row, values[1])
            self.rows.append((row, normalized(" ".join(values[:2]))))
        self.tree.blockSignals(False)
        self.tree.setSortingEnabled(True)
        self.tree.sortItems(0, Qt.AscendingOrder)
        self.status = QLabel()
        self.status.setObjectName("status")
        layout.addWidget(self.status)
        tip = QLabel("Marque os municípios nas caixas. A pesquisa mantém as marcações. Selecionar todos inclui os 399 municípios.")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)

        def button(text, callback):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(callback)
            buttons.addWidget(b)
            return b

        button("Fechar", self.reject)
        buttons.addStretch()
        button("Identificar no mapa", lambda: self.apply("identify"))
        button("Ver Paraná", lambda: self.apply("state"))
        self.zoom = button("Ver município", lambda: self.apply("city"))
        self.zoom.setEnabled(False)
        self.add = button("Exibir camada" if self.project.mapLayer(self.layer.id()) else "Adicionar camada",
                          lambda: self.apply("add"))
        self.add.setObjectName("primary")
        self.tree.itemSelectionChanged.connect(lambda: self.zoom.setEnabled(bool(self.tree.selectedItems())))
        self.tree.itemDoubleClicked.connect(lambda *_: self.apply("city"))
        self.search.textChanged.connect(self.filter_rows)
        self.search.returnPressed.connect(lambda: self.apply("city"))
        self.filter_rows("")
        self.marks.update_count()

    def marked(self, n):
        self.add.setEnabled(n > 0)
        self.add.setText(f"Adicionar ({n})" if n else "Adicionar seleção")

    def selected_layer(self, codes):
        if len(codes) == 399:
            return self.layer
        if not codes:
            raise ValueError("Marque um ou mais municípios.")
        sql = '"CD_MUN" IN (' + ",".join("'" + c + "'" for c in sorted(codes)) + ")"
        for candidate in self.project.mapLayers().values():
            if (isinstance(candidate, QgsVectorLayer) and candidate.isValid()
                    and candidate.customProperty("ambiental/municipios", False)
                    and candidate.subsetString() == sql):
                return candidate
        layer = self.layer.clone()
        if not layer.setSubsetString(sql) or layer.featureCount() != len(codes):
            raise RuntimeError("Não foi possível filtrar a malha municipal.")
        names = sorted(row.text(0) for row, _ in self.rows if row.text(1) in codes)
        title = ", ".join(names) if len(names) <= 3 else f"{len(names)} municípios do Paraná"
        layer.setName(title + " • IBGE 2024")
        layer.setCustomProperty("ambiental/municipios", True)
        return layer

    def filter_rows(self, text):
        term = normalized(text)
        self.tree.clearSelection()
        visible = []
        for row, key in self.rows:
            row.setHidden(term not in key)
            if not row.isHidden():
                visible.append(row)
        if len(visible) == 1:
            self.tree.setCurrentItem(visible[0])
            visible[0].setSelected(True)
        state = "Malha completa no projeto" if self.project.mapLayer(self.layer.id()) else "Malha completa disponível"
        self.status.setText(f"{len(visible)} de {len(self.rows)} municípios   •   {state}")

    def apply(self, mode):
        if mode == "city" and not self.tree.selectedItems():
            return
        try:
            target = self.layer
            if mode == "add":
                target = self.selected_layer(self.marks.values)
            elif mode == "city":
                target = self.selected_layer({self.tree.selectedItems()[0].text(1)})
            if mode != "identify":
                # Atualiza também os limites de seleções salvas em versões anteriores.
                renderer = target.renderer()
                if isinstance(renderer, QgsSingleSymbolRenderer):
                    symbol = renderer.symbol().clone()
                    border = symbol.symbolLayer(0)
                    if border is not None and border.layerType() == "SimpleFill":
                        border.setStrokeColor(QColor("#ffff00"))
                        border.setStrokeWidth(0.5)
                        border.setStrokeWidthUnit(QgsUnitTypes.RenderMillimeters)
                        renderer.setSymbol(symbol)
                at_root(self.project, target)
            if mode in ("city", "add", "state"):
                for other in self.project.mapLayers().values():
                    if other.id() != target.id() and (other.id() == self.layer.id() or other.customProperty("ambiental/municipios", False)):
                        node = self.project.layerTreeRoot().findLayer(other.id())
                        if node:
                            node.setItemVisibilityChecked(False)
            target.setLabelsEnabled(True)
            target.triggerRepaint()
            canvas = self.iface.mapCanvas()
            if mode == "identify":
                self.tool.start(self.layer)
            elif mode in ("city", "state"):
                geom = None
                if mode == "city":
                    fid = self.tree.selectedItems()[0].data(0, Qt.UserRole)
                    geom = self.layer.getFeature(fid).geometry()
                tr = QgsCoordinateTransform(self.layer.crs(), canvas.mapSettings().destinationCrs(), self.project)
                rect = tr.transformBoundingBox(geom.boundingBox() if geom else self.layer.extent())
                rect.scale(1.15)
                canvas.setExtent(rect)
                if geom:
                    canvas.flashGeometries([geom], self.layer.crs())
            canvas.refresh()
            self.accept()
        except Exception as exc:
            self.status.setText(str(exc))
