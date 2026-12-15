"""Limite estadual e inserção de camadas fora do grupo legado."""
import os
from qgis.core import QgsVectorLayer, QgsGeometry, QgsWkbTypes

GROUP = "Áreas protegidas e territórios tradicionais — Paraná"
FILTER_KEY = "ambiental/ibama_ibge_2024"


def at_root(project, layer, visible=True):
    root = project.layerTreeRoot()
    if project.mapLayer(layer.id()) is None:
        project.addMapLayer(layer, False)
    node = root.findLayer(layer.id())
    if node is None:
        node = root.insertLayer(0, layer)
    elif node.parent() != root:
        parent = node.parent()
        copy = node.clone()
        root.insertChildNode(0, copy)
        parent.removeChildNode(node)
        node = copy
        if parent.name() == GROUP and not parent.children():
            parent.parent().removeChildNode(parent)
    node.setItemVisibilityChecked(visible)
    return node


class StateBoundary:
    def __init__(self):
        path = os.path.join(os.path.dirname(__file__), "data", "ibge", "PR_UF_2024.shp")
        layer = QgsVectorLayer(path, "Paraná", "ogr")
        if not layer.isValid() or layer.crs().authid() != "EPSG:4674":
            raise RuntimeError("Limite estadual do IBGE indisponível. Reinstale o complemento.")
        f = next(layer.getFeatures())
        self.area = f.geometry()
        if str(f["CD_UF"]) != "41" or self.area.isEmpty() or not self.area.isGeosValid():
            raise RuntimeError("Limite do Paraná inválido.")
        self.engine = QgsGeometry.createGeometryEngine(self.area.constGet())
        self.engine.prepareGeometry()

    def clip(self, geom):
        if not geom.boundingBox().intersects(self.area.boundingBox()):
            return None
        if self.engine.contains(geom.constGet()):
            return geom
        if not geom.isGeosValid():
            geom = geom.makeValid()
        if not self.engine.intersects(geom.constGet()):
            return None
        result = geom.intersection(self.area)
        if result.lastError():
            raise RuntimeError(result.lastError())
        if result.type() != QgsWkbTypes.PolygonGeometry:
            result.convertGeometryCollectionToSubclass(QgsWkbTypes.PolygonGeometry)
        if result.isEmpty() or result.area() <= 0:
            return None
        result.convertToMultiType()
        return result
