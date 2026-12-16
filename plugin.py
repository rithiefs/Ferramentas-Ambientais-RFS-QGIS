# -*- coding: utf-8 -*-
"""Ferramentas simples para digitalização ambiental no QGIS."""

import json
from hashlib import sha256
import os
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt, QVariant, QTimer
from qgis.PyQt.QtGui import QColor, QFont, QIcon, QPixmap
from qgis.PyQt.QtWidgets import (
    QAction,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QToolButton,
)
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeatureRequest,
    QgsDistanceArea,
    QgsFeature,
    QgsField,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsProject,
    QgsRasterLayer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsUnitTypes,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes,
)


from .catalog import decorate, MENU
from .parana import StateBoundary, at_root, FILTER_KEY


class QgisAmbientalTools:
    """Cria camadas ambientais Shapefile prontas para edição."""

    OPTIONS = {
        "Desflorestamento": {
            "geometry": "Polygon", "color": "255,0,0,255", "prefix": "desflorestamento"
        },
        "Área do imóvel": {
            "geometry": "Polygon", "color": "255,255,0,255", "prefix": "area_imovel"
        },
        "Rio": {
            "geometry": "LineString", "color": "0,0,255,255", "prefix": "rio"
        },
        "Nascente": {
            "geometry": "Point", "color": "64,224,208,255", "prefix": "nascente"
        },
    }

    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.menu = None
        self.toolbar = None
        self.toolbar_button = None
        self.city_tool = None
        self._updating = set()
        # Guarda somente 32 bytes de assinatura por geometria processada.
        self._processed_splits = {}
        self._active = True

    def _icon(self, name):
        return QIcon(os.path.join(os.path.dirname(__file__), "icons", name))

    def initGui(self):
        self._active = True
        if self.menu is not None:
            return
        QgsProject.instance().layersRemoved.connect(self._forget_layers)
        self.menu = QMenu("Ferramentas Ambientais", self.iface.mainWindow())
        self.menu.setObjectName("FerramentasAmbientaisMenu")
        self.menu.setIcon(QIcon(os.path.join(os.path.dirname(__file__), "brasao.jpeg")))
        self.action = self.menu.menuAction()
        self.action.setIconVisibleInMenu(True)
        self.action.setToolTip("Abrir as funções das Ferramentas Ambientais")
        self.menu.setStyleSheet(MENU)
        self.menu.addSection("DIGITALIZAÇÃO")

        option_icons = {
            "Desflorestamento": "desflorestamento.svg",
            "Área do imóvel": "area_imovel.svg",
            "Rio": "rio.svg",
            "Nascente": "nascente.svg",
        }
        for label in self.OPTIONS:
            option = QAction(self._icon(option_icons[label]), label, self.menu)
            option.triggered.connect(lambda checked=False, name=label: self.create_layer(name))
            self.menu.addAction(option)

        self.menu.addSection("PROCESSAMENTO")
        buffer_option = QAction(self._icon("app_buffer.svg"), "APP - Buffer", self.menu)
        buffer_option.triggered.connect(self.open_buffer_dialog)
        self.menu.addAction(buffer_option)
        self.menu.addSection("CONSULTAS  •  PARANÁ")
        city_option = QAction(self._icon("municipios.svg"), "Municípios do Paraná…", self.menu)
        city_option.triggered.connect(self.open_municipalities)
        self.menu.addAction(city_option)
        iat_option = QAction(
            self._icon("iat_embargo.svg"),
            "Áreas Embargadas IAT (WMS)",
            self.menu,
        )
        iat_option.triggered.connect(lambda checked=False: self.load_iat_wms())
        self.menu.addAction(iat_option)
        ibama_option = QAction(
            self._icon("ibama_embargos.svg"),
            "Embargos IBAMA — Paraná",
            self.menu,
        )
        ibama_option.triggered.connect(lambda checked=False: self.load_ibama_embargos_pr())
        self.menu.addAction(ibama_option)
        protected_option = QAction(
            self._icon("areas_protegidas.svg"),
            "Áreas protegidas e territórios…",
            self.menu,
        )
        protected_option.triggered.connect(
            lambda checked=False: self.load_protected_areas_pr()
        )
        self.menu.addAction(protected_option)
        self.menu.addSeparator()
        about_option = QAction(self._icon("sobre.svg"), "Autor e sugestões", self.menu)
        about_option.triggered.connect(self.show_about)
        self.menu.addAction(about_option)

        # addPluginToMenu criaria um segundo submenu com o mesmo título.
        self.iface.pluginMenu().addMenu(self.menu)
        self.toolbar = self.iface.addToolBar("Ferramentas Ambientais")
        self.toolbar.setObjectName("FerramentasAmbientaisToolbar")
        self.toolbar_button = QToolButton(self.toolbar)
        self.toolbar_button.setIcon(self.menu.icon())
        self.toolbar_button.setToolTip("Ferramentas Ambientais — abrir funções")
        self.toolbar_button.setMenu(self.menu)
        self.toolbar_button.setPopupMode(QToolButton.InstantPopup)
        self.toolbar.addWidget(self.toolbar_button)

    def open_municipalities(self):
        from .municipios import MunicipalDialog, IdentifyCity, TITLE
        try:
            if self.city_tool is None:
                self.city_tool = IdentifyCity(self.iface)
            else:
                self.city_tool.stop()
            dialog = MunicipalDialog(self.iface, self.city_tool)
            dialog.exec_()
            dialog.deleteLater()
        except Exception as exc:
            QMessageBox.warning(self.iface.mainWindow(), TITLE, str(exc))

    def load_iat_wms(self):
        """Adiciona ao projeto a camada WMS publicada pelo IAT."""
        project = QgsProject.instance()
        layer_name = "Áreas Embargadas IAT (WMS)"

        # Evita inserir uma cópia toda vez que a opção for acionada.
        for existing in project.mapLayersByName(layer_name):
            if isinstance(existing, QgsRasterLayer) and existing.isValid():
                at_root(project, existing)
                self.iface.setActiveLayer(existing)
                self.iface.messageBar().pushInfo(
                    "Ferramentas Ambientais", "A camada WMS do IAT já está carregada."
                )
                return

        service_url = (
            "https://geopr.iat.pr.gov.br/server/services/00_PUBLICACOES/"
            "%C3%81reas_Autuadas_IAT/MapServer/WMSServer"
        )
        # O provedor WMS do QGIS recebe uma URI textual com os parâmetros do
        # serviço. Usar QString/Python str evita o TypeError de QByteArray.
        uri = (
            f"url={service_url}"
            "&layers=0&styles=&format=image/png&crs=EPSG:3857"
        )
        layer = QgsRasterLayer(uri, layer_name, "wms")
        if not layer.isValid():
            QMessageBox.warning(
                self.iface.mainWindow(),
                "Áreas Embargadas IAT",
                "O QGIS não conseguiu abrir a camada WMS do IAT. Verifique se o serviço está disponível e tente novamente.",
            )
            return

        at_root(project, layer)
        self.iface.setActiveLayer(layer)
        self.iface.messageBar().pushSuccess(
            "Ferramentas Ambientais",
            "Camada WMS do IAT adicionada ao projeto. É necessária conexão à internet para visualizá-la.",
        )

    def load_ibama_embargos_pr(self):
        """Baixa e adiciona ao projeto os polígonos de embargo do IBAMA no Paraná."""
        project = QgsProject.instance()
        layer_name = "Embargos IBAMA — Paraná"
        legacy = []
        for existing in project.mapLayersByName(layer_name):
            if isinstance(existing, QgsVectorLayer) and existing.isValid():
                if existing.customProperty(FILTER_KEY, False):
                    at_root(project, existing)
                    self.iface.setActiveLayer(existing)
                    self.iface.zoomToActiveLayer()
                    self.iface.messageBar().pushInfo("Ferramentas Ambientais", "Embargos do Paraná já carregados.")
                    return
                if existing.providerType() == "memory" and existing.fields().indexOf("Seq_TAD") >= 0:
                    legacy.append(existing)

        # Usa a camada de espelhamento do IAT (camada 9), recortada para o Paraná.
        # O endpoint federal PAMGIA retorna HTTP 403 em algumas conexões do QGIS.
        endpoint = (
            "https://geopr.iat.pr.gov.br/server/rest/services/"
            "Autos_de_infra%C3%A7%C3%A3o_e_embargos_federais_IBAMA_e_ICMBio_MIL1/"
            "MapServer/9/query"
        )
        where = "uf = 'PR'"

        def request_json(parameters):
            request_url = endpoint + "?" + urlencode(parameters)
            request = Request(
                request_url,
                headers={
                    "User-Agent": "FerramentasAmbientaisQGIS/1.16 (QGIS; consulta de dados publicos)",
                    "Accept": "application/geo+json, application/json, */*",
                },
            )
            if not request.full_url.startswith("https://geopr.iat.pr.gov.br/server/rest/services/"):
                raise RuntimeError("Endereço do serviço do IAT inválido.")
            with urlopen(request, timeout=60) as response:  # nosec B310
                payload = json.loads(response.read().decode("utf-8"))
            if "error" in payload:
                error = payload["error"]
                raise RuntimeError(error.get("message", "O serviço do IBAMA retornou um erro."))
            return payload

        self.iface.messageBar().pushInfo(
            "Ferramentas Ambientais",
            "Consultando os embargos do IBAMA no Paraná; a camada só será adicionada após o término da transferência.",
        )
        try:
            boundary = StateBoundary()
            count_payload = request_json({
                "where": where,
                "returnCountOnly": "true",
                "f": "json",
            })
            expected = int(count_payload.get("count", 0))
            if expected <= 0:
                QMessageBox.information(
                    self.iface.mainWindow(),
                    "Embargos IBAMA — Paraná",
                    "O serviço oficial não retornou áreas embargadas para o Paraná.",
                )
                return

            crs = QgsCoordinateReferenceSystem("EPSG:4674")
            if not crs.isValid():
                raise RuntimeError("Não foi possível carregar o SRC EPSG:4674.")
            layer = QgsVectorLayer(
                "MultiPolygon?crs=EPSG:4674", layer_name, "memory"
            )
            if not layer.isValid():
                raise RuntimeError("Não foi possível preparar a camada temporária.")

            provider = layer.dataProvider()
            provider.addAttributes([
                QgsField("Seq_TAD", QVariant.LongLong),
                QgsField("Termo", QVariant.String),
                QgsField("Municipio", QVariant.String),
                QgsField("Imovel", QVariant.String),
                QgsField("Data_Embargo", QVariant.String),
                QgsField("Area_ha", QVariant.Double),
                QgsField("Auto_Infracao", QVariant.String),
                QgsField("Bioma", QVariant.String),
                QgsField("Descricao", QVariant.String),
            ])
            layer.updateFields()

            out_fields = (
                "objectid,uf,seq_tad,num_tad,dat_embargo,municipio,nome_imovel,"
                "qtd_area_embargada,num_auto_infracao,des_tipo_bioma,des_infracao"
            )
            page_size = 500
            offset = 0
            downloaded = 0
            added = clipped = 0
            while offset < expected:
                payload = request_json({
                    "where": where,
                    "outFields": out_fields,
                    "returnGeometry": "true",
                    "outSR": "4674",
                    "resultOffset": str(offset),
                    "resultRecordCount": str(min(page_size, expected - offset)),
                    "orderByFields": "objectid",
                    "f": "geojson",
                })
                features = payload.get("features", [])
                if not features:
                    break

                batch = []
                for item in features:
                    source_geometry = item.get("geometry")
                    if not source_geometry:
                        continue
                    geometry_type = source_geometry.get("type")
                    coordinates = source_geometry.get("coordinates")

                    def coordinate_text(position):
                        if not isinstance(position, (list, tuple)) or len(position) < 2:
                            raise ValueError("Coordenada GeoJSON inválida.")
                        return f"{float(position[0]):.15g} {float(position[1]):.15g}"

                    def ring_text(ring):
                        if not isinstance(ring, (list, tuple)) or len(ring) < 4:
                            raise ValueError("Anel poligonal GeoJSON inválido.")
                        return "(" + ", ".join(coordinate_text(point) for point in ring) + ")"

                    def polygon_text(rings):
                        if not isinstance(rings, (list, tuple)) or not rings:
                            raise ValueError("Polígono GeoJSON sem anéis.")
                        return "(" + ", ".join(ring_text(ring) for ring in rings) + ")"

                    if geometry_type == "Polygon":
                        wkt = "POLYGON " + polygon_text(coordinates)
                    elif geometry_type == "MultiPolygon":
                        if not isinstance(coordinates, (list, tuple)) or not coordinates:
                            raise ValueError("Multipolígono GeoJSON sem partes.")
                        wkt = "MULTIPOLYGON (" + ", ".join(
                            polygon_text(polygon) for polygon in coordinates
                        ) + ")"
                    else:
                        raise ValueError(
                            f"Tipo de geometria GeoJSON não suportado: {geometry_type}."
                        )

                    geometry = QgsGeometry.fromWkt(wkt)
                    if geometry.isNull() or geometry.isEmpty():
                        raise ValueError("O QGIS não conseguiu converter uma geometria GeoJSON.")
                    geometry.convertToMultiType()

                    properties = item.get("properties", {}) or {}
                    if str(properties.get("uf", "")).strip().upper() != "PR":
                        continue
                    original = geometry
                    geometry = boundary.clip(original)
                    if geometry is None:
                        continue
                    if geometry is not original:
                        clipped += 1
                    embargo_date = properties.get("dat_embargo")
                    if embargo_date not in (None, ""):
                        try:
                            embargo_date = datetime.fromtimestamp(
                                float(embargo_date) / 1000.0, timezone.utc
                            ).strftime("%d/%m/%Y")
                        except (TypeError, ValueError, OSError, OverflowError):
                            embargo_date = str(embargo_date)
                    else:
                        embargo_date = ""

                    feature = QgsFeature(layer.fields())
                    feature.setGeometry(geometry)
                    feature.setAttributes([
                        properties.get("seq_tad"),
                        properties.get("num_tad"),
                        properties.get("municipio"),
                        properties.get("nome_imovel"),
                        embargo_date,
                        properties.get("qtd_area_embargada"),
                        properties.get("num_auto_infracao"),
                        properties.get("des_tipo_bioma"),
                        properties.get("des_infracao"),
                    ])
                    batch.append(feature)

                if batch:
                    result = provider.addFeatures(batch)
                    if isinstance(result, tuple) and not result[0]:
                        raise RuntimeError("O QGIS não conseguiu inserir todas as geometrias recebidas.")
                    added += len(batch)
                downloaded += len(features)
                offset += len(features)
                self.iface.messageBar().pushInfo(
                    "Ferramentas Ambientais",
                    f"Embargos IBAMA — Paraná: {min(downloaded, expected)} de {expected} registros consultados.",
                )

            if downloaded < expected:
                raise RuntimeError(
                    f"A transferência foi interrompida: recebidos {downloaded} de {expected} registros."
                )
            if added == 0:
                raise RuntimeError("O serviço não retornou geometrias válidas para o Paraná.")

            layer.updateExtents()
            symbol = QgsFillSymbol.createSimple({
                "style": "solid",
                "color": "225,35,35,65",
                "outline_style": "solid",
                "outline_color": "165,20,20,255",
                "outline_width": "0.35",
                "outline_width_unit": "MM",
                "joinstyle": "round",
            })
            layer.renderer().setSymbol(symbol)
            layer.triggerRepaint()
            layer.setCustomProperty(FILTER_KEY, True)
            layer.setFieldAlias(layer.fields().indexOf("Area_ha"), "Área original do embargo (ha)")
            at_root(project, layer)
            for previous in legacy:
                at_root(project, previous, False)
                previous.setName("Embargos IBAMA — versão anterior sem filtro")
            self.iface.setActiveLayer(layer)
            self.iface.zoomToActiveLayer()
            self.iface.messageBar().pushSuccess(
                "Ferramentas Ambientais",
                f"IBAMA • PR | {added} exibidos, {downloaded-added} descartados e {clipped} recortados no limite estadual. A área informada é a original.",
            )
        except Exception as exc:
            QMessageBox.warning(
                self.iface.mainWindow(),
                "Embargos IBAMA — Paraná",
                "Não foi possível carregar todas as áreas embargadas do IBAMA no Paraná. "
                f"Confira a conexão ou tente novamente. Detalhe: {exc}",
            )

    def load_protected_areas_pr(self):
        sources = [
            ("CNUC — registro nacional recortado ao Paraná (MMA/ANEEL)", "https://sigel.aneel.gov.br/arcgis/rest/services/Web_Layer_UFV_Areas_Especiais/MapServer/36", "245,200,50,35", "175,120,0,255"),
            ("UCs estaduais — IAT", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/unidades_conservacao_estaduais/FeatureServer/0", "105,180,90,55", "32,112,45,255"),
            ("UCs federais — IAT", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/iap_uc_fed_12_20/FeatureServer/0", "95,160,230,55", "30,80,160,255"),
            ("UCs municipais — Curitiba (IPPUC)", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/uc_municipal_curitiba_ippuc/FeatureServer/0", "240,125,80,55", "180,65,35,255"),
            ("RPPNs estaduais — IAT", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/iap_rppn_estadual_pr/FeatureServer/0", "190,120,210,55", "115,50,145,255"),
            ("RPPNs federais — IAT", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/iap_rppn_federal_pr/FeatureServer/0", "220,170,80,55", "150,100,25,255"),
            ("ARESUR — Faxinais (IAT)", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/aresur_faxinais/FeatureServer/0", "30,170,160,55", "15,105,100,255"),
            ("Terras indígenas — FUNAI/IAT", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/Terras_Ind%C3%ADgenas_FUNAI/FeatureServer/0", "220,50,50,45", "150,25,25,255"),
            ("Territórios quilombolas — INCRA/IAT", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/quilombolas_incra/FeatureServer/0", "145,95,50,55", "95,55,20,255"),
            ("Faxinais tradicionais — IAT/CAR", "https://geopr.iat.pr.gov.br/server/rest/services/00_PUBLICACOES/iap_ptcar_faxinais_a/FeatureServer/0", "80,175,85,55", "30,105,40,255"),
        ]

        local_sources = [
            ("Complemento local — CNUC enviado (Paraná)", "data/cnuc/UNC_21_BR_CEM_V2.shp", '\"SIGLA_UF\" = \'PR\'', "245,200,50,35", "175,120,0,255"),
            ("Complemento local — UCs federais enviadas (RAR 2022)", "data/uc_federal_completo/LimiteUCs_122022_a.shp", '\"UFAbrang\" LIKE \'%PR%\'', "95,160,230,55", "30,80,160,255"),
            ("Complemento local — UCs estaduais IAT enviadas", "data/uc_estaduais/Unidades_de_Conserva__o_Estaduais.shp", "", "105,180,90,55", "32,112,45,255"),
            ("Complemento local — UC municipal de Guarapuava", "data/uc_municipal/Uc_municipal.shp", "", "240,125,80,55", "180,65,35,255"),
            ("Complemento local — RPPNs ICMBio enviadas", "data/rppn_icmbio/PR.shp", "", "190,120,210,55", "115,50,145,255"),
        ]
        from .catalog import Catalog
        dialog = Catalog(self.iface, sources, local_sources)
        dialog.exec_()
        dialog.deleteLater()

    def show_about(self):
        dialog = QDialog(self.iface.mainWindow())
        dialog.setWindowTitle("Ferramentas Ambientais — Sobre")
        dialog.setMinimumWidth(440)
        layout = QVBoxLayout(dialog)
        decorate(dialog, layout, "Ferramentas Ambientais", "PARANÁ    /    VERSÃO 1.21.8")
        logo = QLabel(dialog)
        pixmap = QPixmap(os.path.join(os.path.dirname(__file__), "brasao.jpeg"))
        if not pixmap.isNull():
            logo.setPixmap(pixmap.scaledToWidth(160, Qt.SmoothTransformation))
            logo.setAlignment(Qt.AlignCenter)
            layout.addWidget(logo)
        layout.addWidget(QLabel("Autor: Rithie Ferreira dos Santos", dialog))
        contact = QLabel('Sugestões: <a href="mailto:ambiental.rithie@gmail.com">ambiental.rithie@gmail.com</a>', dialog)
        contact.setOpenExternalLinks(True)
        layout.addWidget(contact)
        buttons = QDialogButtonBox(QDialogButtonBox.Close, parent=dialog)
        buttons.rejected.connect(dialog.reject)
        buttons.clicked.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec_()
        dialog.deleteLater()

    def _forget_layers(self, ids):
        if self._processed_splits:
            removed = set(ids)
            self._processed_splits = {k: v for k, v in self._processed_splits.items()
                                      if k[0] not in removed}

    def unload(self):
        self._active = False
        self._processed_splits.clear()
        if self.menu is not None:
            QgsProject.instance().layersRemoved.disconnect(self._forget_layers)
        if self.city_tool is not None:
            self.city_tool.stop()
            self.city_tool.deleteLater()
            self.city_tool = None
        if self.action:
            self.iface.pluginMenu().removeAction(self.action)
            self.action = None
        if self.toolbar is not None:
            self.iface.mainWindow().removeToolBar(self.toolbar)
            self.toolbar.deleteLater()
            self.toolbar = None
        self.toolbar_button = None
        if self.menu is not None:
            self.menu.deleteLater()
            self.menu = None

    def create_layer(self, kind):
        cfg = self.OPTIONS[kind]
        default_path = f"{cfg['prefix']}.shp"
        path, _ = QFileDialog.getSaveFileName(
            self.iface.mainWindow(),
            f"Criar camada — {kind}",
            default_path,
            "ESRI Shapefile (*.shp)",
        )
        if not path:
            return
        if not path.lower().endswith(".shp"):
            path += ".shp"

        project = QgsProject.instance()
        crs = QgsCoordinateReferenceSystem("EPSG:31982")
        if not crs.isValid():
            QMessageBox.critical(
                self.iface.mainWindow(), "SRC indisponível", "Não foi possível carregar o SRC EPSG:31982."
            )
            return

        template = QgsVectorLayer(
            f"{cfg['geometry']}?crs={crs.authid()}", kind, "memory"
        )
        if not template.isValid():
            QMessageBox.critical(
                self.iface.mainWindow(), "Erro ao criar camada", "Não foi possível preparar a geometria da camada."
            )
            return

        provider = template.dataProvider()
        provider.addAttributes([QgsField("id", QVariant.String, "string", 80)])
        if cfg["geometry"] == "Polygon":
            provider.addAttributes([
                QgsField("area", QVariant.Double, "double", 20, 2),
                QgsField("Perimetro", QVariant.Double, "double", 20, 2),
            ])
        elif cfg["geometry"] == "LineString":
            # Shapefile limita nomes físicos de campo a 10 caracteres.
            # O alias preserva o nome completo na tabela de atributos do QGIS.
            provider.addAttributes([QgsField("Compriment", QVariant.Double, "double", 20, 2)])
        template.updateFields()

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "ESRI Shapefile"
        options.fileEncoding = "UTF-8"
        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            template, path, project.transformContext(), options
        )
        if result[0] != QgsVectorFileWriter.NoError:
            QMessageBox.critical(
                self.iface.mainWindow(),
                "Erro ao criar camada",
                result[1] or "Não foi possível gravar o Shapefile.",
            )
            return

        layer = QgsVectorLayer(path, kind, "ogr")
        if not layer.isValid():
            QMessageBox.critical(
                self.iface.mainWindow(), "Erro ao abrir camada", "O Shapefile foi criado, mas não pôde ser aberto no QGIS."
            )
            return

        if cfg["geometry"] == "LineString":
            length_idx = layer.fields().indexFromName("Compriment")
            if length_idx >= 0:
                layer.setFieldAlias(length_idx, "Comprimento")

        self._apply_symbology(layer, cfg)
        if kind == "Desflorestamento":
            self._apply_deforestation_labels(layer)
        project.addMapLayer(layer)
        if cfg["geometry"] in ("Polygon", "LineString"):
            self._connect_measurement_updates(layer)
        if kind == "Desflorestamento":
            layer.featureAdded.connect(
                lambda fid, lyr=layer: self._schedule_deforestation_split(lyr, fid)
            )
            # Também observa geometrias modificadas, inclusive ao repetir a operação
            # na mesma camada ou corrigir uma feição já digitalizada.
            layer.geometryChanged.connect(
                lambda fid, geom, lyr=layer: self._schedule_deforestation_split(lyr, fid)
            )

        self.iface.setActiveLayer(layer)
        if not layer.startEditing():
            QMessageBox.warning(
                self.iface.mainWindow(), "Camada criada", "A camada foi criada, mas não entrou em modo de edição. Ative a edição manualmente."
            )
            return
        self.iface.actionAddFeature().trigger()
        if cfg["geometry"] == "Polygon":
            message = (
                f"Camada {kind} pronta. Preencha id; area (ha) e Perimetro (m) "
                "serão calculados automaticamente com duas casas decimais."
            )
        elif cfg["geometry"] == "LineString":
            message = (
                f"Camada {kind} pronta. Preencha id; Comprimento (m) será calculado "
                "automaticamente com duas casas decimais."
            )
        else:
            message = f"Camada {kind} pronta. Preencha o campo id para identificar a feição."
        self.iface.messageBar().pushSuccess("Ferramentas Ambientais", message)

    def _live_source(self, layer):
        """Ignora eventos pendentes de camadas removidas ou de outro projeto."""
        return (self._active and layer is not None and not sip.isdeleted(layer)
                and QgsProject.instance().mapLayer(layer.id()) is layer
                and layer.isValid() and layer.isEditable())

    def _schedule_deforestation_split(self, layer, fid):
        """Agenda a separação e dá tempo ao QGIS para concluir a geometria."""
        QTimer.singleShot(
            500,
            lambda lyr=layer, feature_id=fid: self._split_deforestation_feature(
                lyr, feature_id, 0, None
            ),
        )

    def _split_deforestation_feature(self, layer, fid, attempt=0, previous_wkb=None):
        """Mantém fora da APP na camada de origem e grava a parte interna em outra camada."""
        if not self._live_source(layer):
            return

        feature = layer.getFeature(fid)
        if not feature.isValid() or feature.geometry().isNull() or feature.geometry().isEmpty():
            # IDs temporários do provedor podem não estar disponíveis imediatamente
            # após a digitalização; tenta novamente em vez de descartar o evento.
            if attempt < 12:
                QTimer.singleShot(
                    500,
                    lambda lyr=layer, feature_id=fid, n=attempt + 1, wkb=previous_wkb:
                        self._split_deforestation_feature(lyr, feature_id, n, wkb),
                )
            return

        geometry = QgsGeometry(feature.geometry())
        signature = sha256(geometry.asWkb()).digest()
        # Exige duas leituras iguais: evita operar numa geometria ainda em atualização.
        if previous_wkb is None or previous_wkb != signature:
            if attempt < 12:
                QTimer.singleShot(
                    350,
                    lambda lyr=layer, feature_id=fid, n=attempt + 1, wkb=signature:
                        self._split_deforestation_feature(lyr, feature_id, n, wkb),
                )
            return

        key = (layer.id(), fid)
        if self._processed_splits.get(key) == signature:
            return

        project = QgsProject.instance()
        app_geometries = []
        for app_layer in project.mapLayersByName("APP"):
            if not isinstance(app_layer, QgsVectorLayer) or not app_layer.isValid() or app_layer.geometryType() != 2:
                continue
            if not app_layer.crs().isValid():
                continue
            transform = None
            if app_layer.crs() != layer.crs():
                transform = QgsCoordinateTransform(app_layer.crs(), layer.crs(), project.transformContext())
            request = QgsFeatureRequest().setNoAttributes()
            if transform is None:
                request.setFilterRect(geometry.boundingBox())
            for app_feature in app_layer.getFeatures(request):
                app_geometry = QgsGeometry(app_feature.geometry())
                if app_geometry.isNull() or app_geometry.isEmpty():
                    continue
                if transform is not None and app_geometry.transform(transform) != 0:
                    QMessageBox.warning(
                        self.iface.mainWindow(), "Separação da APP",
                        f'Não foi possível reprojetar uma geometria da camada "{app_layer.name()}".'
                    )
                    return
                if geometry.boundingBox().intersects(app_geometry.boundingBox()):
                    app_geometries.append(app_geometry)

        if not app_geometries:
            return
        app_union = QgsGeometry.unaryUnion(app_geometries)
        if app_union.isNull() or app_union.isEmpty():
            return
        if not app_union.isGeosValid():
            app_union = app_union.makeValid()

        original = QgsGeometry(feature.geometry())
        if not original.isGeosValid():
            original = original.makeValid()
        try:
            inside = original.intersection(app_union)
            outside = original.difference(app_union)
        except Exception as exc:
            QMessageBox.warning(
                self.iface.mainWindow(), "Separação da APP",
                f"Não foi possível separar o polígono pela APP: {exc}"
            )
            return

        if inside.isNull() or inside.isEmpty():
            # Marca somente a geometria estável atual; uma edição posterior terá
            # outra assinatura e será processada normalmente.
            self._processed_splits[key] = signature
            return
        if not inside.isGeosValid():
            inside = inside.makeValid()
        if not outside.isNull() and not outside.isEmpty() and not outside.isGeosValid():
            outside = outside.makeValid()

        # Cada parte vira uma feição simples, com área e rótulo próprios.
        inside_parts = self._singlepart_polygon_geometries(inside)
        outside_parts = self._singlepart_polygon_geometries(outside)
        if not inside_parts:
            return

        output_layer = self._get_deforestation_app_layer(layer)
        if output_layer is None:
            return
        for part in inside_parts:
            if not self._append_deforestation_app_feature(output_layer, layer, feature, part):
                return

        if not outside_parts:
            changed = layer.deleteFeature(fid)
        else:
            changed = layer.changeGeometry(fid, outside_parts[0])
            if changed:
                for field_idx, value in self._geometry_measure_values(layer, outside_parts[0]).items():
                    layer.changeAttributeValue(fid, field_idx, value)
                for part in outside_parts[1:]:
                    if not self._add_split_source_feature(layer, feature, part):
                        changed = False
                        break
        if not changed:
            QMessageBox.warning(
                self.iface.mainWindow(), "Separação da APP",
                "A parte dentro da APP foi criada, mas não foi possível atualizar a feição original."
            )
            return

        self._processed_splits[key] = signature
        self.iface.messageBar().pushSuccess(
            "Ferramentas Ambientais",
            "Desflorestamento separado pela APP: a parte externa permanece em Desflorestamento e a parte interna foi salva em Desflorestamento APP."
        )

    def _get_deforestation_app_layer(self, source_layer):
        """Abre ou cria o Shapefile persistente para os polígonos dentro da APP."""
        project = QgsProject.instance()
        source_uri = source_layer.dataProvider().dataSourceUri().split("|")[0]
        folder = os.path.dirname(os.path.abspath(source_uri))
        path = os.path.join(folder, "Desflorestamento_APP.shp")

        # O projeto é o proprietário das camadas. Nunca guardar wrappers de
        # saída entre chamadas, pois removeMapLayer destrói o objeto C++.
        normalized_path = os.path.normcase(os.path.realpath(path))
        for candidate in project.mapLayers().values():
            if (not isinstance(candidate, QgsVectorLayer) or sip.isdeleted(candidate)
                    or not candidate.isValid() or candidate.providerType() != "ogr"
                    or candidate.id() == source_layer.id()):
                continue
            candidate_uri = candidate.source().split("|")[0]
            if os.path.normcase(os.path.realpath(candidate_uri)) != normalized_path:
                continue
            if candidate.fields().names() != source_layer.fields().names():
                QMessageBox.warning(
                    self.iface.mainWindow(), "Separação da APP",
                    "A camada Desflorestamento APP tem campos diferentes da origem. Verifique o arquivo de saída."
                )
                return None
            return candidate

        if not os.path.exists(path):
            crs = QgsCoordinateReferenceSystem("EPSG:31982")
            template = QgsVectorLayer(f"MultiPolygon?crs={crs.authid()}", "Desflorestamento APP", "memory")
            template.dataProvider().addAttributes(list(source_layer.fields()))
            template.updateFields()
            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = "ESRI Shapefile"
            options.fileEncoding = "UTF-8"
            result = QgsVectorFileWriter.writeAsVectorFormatV3(
                template, path, project.transformContext(), options
            )
            if result[0] != QgsVectorFileWriter.NoError:
                QMessageBox.critical(
                    self.iface.mainWindow(), "Separação da APP",
                    result[1] or "Não foi possível criar o Shapefile Desflorestamento APP."
                )
                return None

        output = QgsVectorLayer(path, "Desflorestamento APP", "ogr")
        if not output.isValid():
            QMessageBox.critical(
                self.iface.mainWindow(), "Separação da APP",
                "Não foi possível abrir o Shapefile Desflorestamento APP."
            )
            return None
        expected_fields = [field.name() for field in source_layer.fields()]
        output_fields = [field.name() for field in output.fields()]
        if output_fields != expected_fields:
            QMessageBox.critical(
                self.iface.mainWindow(), "Separação da APP",
                "O Shapefile Desflorestamento APP existente não tem os mesmos campos da camada de origem. Escolha outra pasta ou renomeie o arquivo existente."
            )
            return None
        self._apply_symbology(output, self.OPTIONS["Desflorestamento"])
        self._apply_deforestation_labels(output)
        project.addMapLayer(output)
        return output

    @staticmethod
    def _singlepart_polygon_geometries(geometry):
        """Retorna cada componente poligonal como uma geometria simples."""
        if geometry is None or geometry.isNull() or geometry.isEmpty():
            return []
        if geometry.type() != QgsWkbTypes.PolygonGeometry:
            return []
        if not geometry.isMultipart():
            return [QgsGeometry(geometry)]
        parts = []
        for child in geometry.asGeometryCollection():
            parts.extend(QgisAmbientalTools._singlepart_polygon_geometries(child))
        return parts

    def _add_split_source_feature(self, layer, source_feature, geometry):
        """Adiciona uma parte externa como feição simples com medidas próprias."""
        feature = QgsFeature(layer.fields())
        feature.setGeometry(geometry)
        feature.setAttributes(source_feature.attributes())
        for field_idx, value in self._geometry_measure_values(layer, geometry).items():
            feature.setAttribute(field_idx, value)
        if not layer.addFeature(feature):
            QMessageBox.warning(
                self.iface.mainWindow(), "Separação da APP",
                "Não foi possível gravar uma das partes externas do desflorestamento."
            )
            return False
        return True

    def _append_deforestation_app_feature(self, output_layer, source_layer, source_feature, geometry):
        """Acrescenta uma parte interna simples e recalcula suas medidas."""
        if not output_layer.startEditing():
            QMessageBox.warning(
                self.iface.mainWindow(), "Separação da APP",
                "Não foi possível iniciar a edição da camada Desflorestamento APP."
            )
            return False

        output_feature = QgsFeature(output_layer.fields())
        output_feature.setGeometry(geometry)
        values = []
        for output_field in output_layer.fields():
            source_idx = source_layer.fields().indexFromName(output_field.name())
            values.append(source_feature.attribute(source_idx) if source_idx >= 0 else None)
        for field_idx, value in self._geometry_measure_values(output_layer, geometry).items():
            values[field_idx] = value
        output_feature.setAttributes(values)
        if not output_layer.addFeature(output_feature):
            output_layer.rollBack()
            QMessageBox.warning(
                self.iface.mainWindow(), "Separação da APP",
                "Não foi possível acrescentar a feição interna à camada Desflorestamento APP."
            )
            return False
        if not output_layer.commitChanges():
            errors = "; ".join(output_layer.commitErrors())
            output_layer.rollBack()
            QMessageBox.warning(
                self.iface.mainWindow(), "Separação da APP",
                f"Não foi possível salvar a parte interna à APP. {errors}"
            )
            return False
        return True

    @staticmethod
    def _geometry_measure_values(layer, geometry):
        """Calcula area em hectares e perímetro em metros para uma geometria."""
        project = QgsProject.instance()
        measure = QgsDistanceArea()
        measure.setSourceCrs(layer.crs(), project.transformContext())
        ellipsoid = project.ellipsoid()
        if not ellipsoid or ellipsoid == "NONE":
            ellipsoid = layer.crs().ellipsoidAcronym()
        if ellipsoid and ellipsoid != "NONE":
            measure.setEllipsoid(ellipsoid)
        values = {}
        area_idx = layer.fields().indexFromName("area")
        perimeter_idx = layer.fields().indexFromName("Perimetro")
        if area_idx >= 0:
            area_sqm = measure.measureArea(geometry)
            values[area_idx] = round(
                measure.convertAreaMeasurement(area_sqm, QgsUnitTypes.AreaHectares), 2
            )
        if perimeter_idx >= 0:
            perimeter = measure.measurePerimeter(geometry)
            values[perimeter_idx] = round(
                measure.convertLengthMeasurement(perimeter, QgsUnitTypes.DistanceMeters), 2
            )
        return values

    def open_buffer_dialog(self):
        """Abre o formulário de buffers para uma ou várias camadas vetoriais."""
        project = QgsProject.instance()
        layers = [
            layer for layer in project.mapLayers().values()
            if isinstance(layer, QgsVectorLayer)
            and layer.isValid()
            and layer.geometryType() in (0, 1, 2)
        ]
        if not layers:
            QMessageBox.information(
                self.iface.mainWindow(), "Buffer", "Adicione ao projeto pelo menos uma camada vetorial com geometria."
            )
            return

        dialog = QDialog(self.iface.mainWindow())
        dialog.setWindowTitle("APP - Buffer")
        visible_rows = min(len(layers), 8)
        dialog.resize(780, min(370 + visible_rows * 44, 640))
        dialog.setMinimumSize(600, 260)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        decorate(dialog, layout, "Faixas de proteção", "PROCESSAMENTO    /    APP • BUFFER")
        tip = QLabel("Marque as camadas e ajuste as distâncias em metros. Para linhas, escolha também o lado.")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        from qgis.PyQt.QtWidgets import QLineEdit
        search = QLineEdit()
        search.setPlaceholderText("Filtrar por nome ou tipo de geometria…")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        scroll = QScrollArea(dialog)
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(150)
        scroll.setFrameShape(QScrollArea.NoFrame)
        rows_widget = QWidget(scroll)
        rows_widget.setObjectName("rows")
        grid = QGridLayout(rows_widget)
        grid.setContentsMargins(6, 6, 10, 6)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        grid.setColumnStretch(1, 1)
        grid.setColumnMinimumWidth(3, 155)
        grid.addWidget(QLabel("Usar"), 0, 0)
        grid.addWidget(QLabel("Camada (tipo)"), 0, 1)
        grid.addWidget(QLabel("Lado"), 0, 2)
        grid.addWidget(QLabel("Distância (m)"), 0, 3)

        row_controls = []
        for row, layer in enumerate(layers, start=1):
            checkbox = QCheckBox(rows_widget)
            geometry_names = {0: "Ponto", 1: "Linha", 2: "Polígono"}
            geometry_type = layer.geometryType()
            name_label = QLabel(f"{layer.name()} ({geometry_names.get(geometry_type, 'Geometria')})", rows_widget)
            name_label.setTextFormat(Qt.PlainText)
            name_label.setWordWrap(True)
            name_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            name_label.setToolTip(layer.name())
            checkbox.setMinimumSize(24, 26)
            checkbox.setToolTip(layer.name())
            mode_combo = None
            if geometry_type == 1:
                mode_combo = QComboBox(rows_widget)
                mode_combo.addItems(["Geral", "Direita", "Esquerda"])
                grid.addWidget(mode_combo, row, 2)
            else:
                # Não exibe controle de lado para ponto ou polígono.
                grid.addWidget(QWidget(rows_widget), row, 2)
            distance_box = QDoubleSpinBox(rows_widget)
            distance_box.setMinimumHeight(32)
            distance_box.setDecimals(2)
            distance_box.setRange(0.01, 1000000.0)
            distance_box.setSingleStep(1.0)
            distance_box.setValue(50.0 if geometry_type == 0 else 30.0)
            distance_box.setSuffix(" m")
            grid.addWidget(checkbox, row, 0, Qt.AlignVCenter)
            grid.addWidget(name_label, row, 1, Qt.AlignVCenter)
            grid.addWidget(distance_box, row, 3)
            row_controls.append((layer, checkbox, mode_combo, distance_box))

        scroll.setWidget(rows_widget)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=dialog)
        from .catalog import normalized
        ok = buttons.button(QDialogButtonBox.Ok)
        ok.setObjectName("primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")

        def update_rows(*args):
            term = normalized(search.text())
            count = 0
            for row, (layer, check, mode, distance) in enumerate(row_controls, 1):
                visible = term in normalized(grid.itemAtPosition(row, 1).widget().text())
                for column in range(4):
                    grid.itemAtPosition(row, column).widget().setVisible(visible)
                count += int(check.isChecked())
            ok.setText(f"Criar APP ({count})")
            ok.setEnabled(count > 0)

        search.textChanged.connect(update_rows)
        for _, check, _, _ in row_controls:
            check.toggled.connect(update_rows)
        update_rows()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        result = dialog.exec_()
        dialog.deleteLater()
        if result != QDialog.Accepted:
            return
        selected = [
            (layer, distance_box.value(), mode_combo.currentText() if mode_combo else "Geral")
            for layer, checkbox, mode_combo, distance_box in row_controls
            if checkbox.isChecked()
        ]
        if not selected:
            QMessageBox.warning(self.iface.mainWindow(), "Buffer", "Selecione pelo menos uma camada.")
            return

        folder = QFileDialog.getExistingDirectory(
            self.iface.mainWindow(), "Escolha a pasta para salvar a camada APP"
        )
        if not folder:
            return
        path = os.path.join(folder, "APP.shp")

        self._create_dissolved_buffer(selected, path)

    def _create_dissolved_buffer(self, selected, path):
        """Gera buffers métricos por camada, transforma para EPSG:31982 e dissolve o resultado."""
        project = QgsProject.instance()
        target_crs = QgsCoordinateReferenceSystem("EPSG:31982")
        if not target_crs.isValid():
            QMessageBox.critical(self.iface.mainWindow(), "SRC indisponível", "Não foi possível carregar o SRC EPSG:31982.")
            return

        buffer_geometries = []
        segments = 8
        for layer, distance, mode in selected:
            if not layer.crs().isValid():
                QMessageBox.warning(
                    self.iface.mainWindow(), "Buffer", f'A camada "{layer.name()}" não tem um SRC válido.'
                )
                return
            transform = QgsCoordinateTransform(layer.crs(), target_crs, project.transformContext())
            if mode == "Geral":
                for feature in layer.getFeatures(QgsFeatureRequest().setNoAttributes()):
                    geometry = QgsGeometry(feature.geometry())
                    if geometry.isNull() or geometry.isEmpty():
                        continue
                    if geometry.transform(transform) != 0:
                        QMessageBox.warning(
                            self.iface.mainWindow(), "Buffer", f'Não foi possível reprojetar a geometria da camada "{layer.name()}".'
                        )
                        return
                    buffered = geometry.buffer(distance, segments)
                    if buffered and not buffered.isNull() and not buffered.isEmpty():
                        buffer_geometries.append(buffered)
            else:
                # O buffer unilateral é suportado apenas para linhas; cada camada
                # recebe seu próprio lado e distância antes da dissolução final.
                try:
                    import processing
                except ImportError:
                    QMessageBox.critical(
                        self.iface.mainWindow(), "APP - Buffer",
                        "O algoritmo de buffer unilateral do QGIS não está disponível nesta sessão."
                    )
                    return

                line_layer = QgsVectorLayer("MultiLineString?crs=EPSG:31982", "linhas_buffer", "memory")
                line_provider = line_layer.dataProvider()
                transformed_lines = []
                for feature in layer.getFeatures(QgsFeatureRequest().setNoAttributes()):
                    geometry = QgsGeometry(feature.geometry())
                    if geometry.isNull() or geometry.isEmpty():
                        continue
                    if geometry.transform(transform) != 0:
                        QMessageBox.warning(
                            self.iface.mainWindow(), "Buffer", f'Não foi possível reprojetar a geometria da camada "{layer.name()}".'
                        )
                        return
                    geometry.convertToMultiType()
                    line_feature = QgsFeature(line_layer.fields())
                    line_feature.setGeometry(geometry)
                    transformed_lines.append(line_feature)
                if not transformed_lines:
                    continue
                line_provider.addFeatures(transformed_lines)
                transformed_lines.clear()
                line_layer.updateExtents()
                side_value = 0 if mode == "Esquerda" else 1
                try:
                    result = processing.run("native:singlesidedbuffer", {
                        "INPUT": line_layer,
                        "DISTANCE": distance,
                        "SEGMENTS": segments,
                        "SIDE": side_value,
                        "JOIN_STYLE": 0,
                        "MITER_LIMIT": 2.0,
                        "OUTPUT": "memory:",
                    })
                except Exception as exc:
                    QMessageBox.critical(
                        self.iface.mainWindow(), "Erro no buffer unilateral",
                        f'Falha ao processar a camada "{layer.name()}": {exc}'
                    )
                    return
                buffered_layer = result.get("OUTPUT")
                if isinstance(buffered_layer, str):
                    buffered_layer = QgsVectorLayer(buffered_layer, "buffer_unilateral", "ogr")
                if not buffered_layer or not buffered_layer.isValid():
                    QMessageBox.warning(
                        self.iface.mainWindow(), "APP - Buffer",
                        f'Não foi possível obter o resultado unilateral da camada "{layer.name()}".'
                    )
                    return
                for buffered_feature in buffered_layer.getFeatures(QgsFeatureRequest().setNoAttributes()):
                    buffered = QgsGeometry(buffered_feature.geometry())
                    if not buffered.isNull() and not buffered.isEmpty():
                        buffer_geometries.append(buffered)

        if not buffer_geometries:
            QMessageBox.warning(self.iface.mainWindow(), "Buffer", "Não foi possível gerar buffers para as feições selecionadas.")
            return

        dissolved = QgsGeometry.unaryUnion(buffer_geometries)
        buffer_geometries.clear()
        if dissolved.isNull() or dissolved.isEmpty():
            QMessageBox.warning(self.iface.mainWindow(), "Buffer", "A união dos buffers não produziu uma geometria válida.")
            return
        if not dissolved.isGeosValid():
            dissolved = dissolved.makeValid()
        if dissolved.isNull() or dissolved.isEmpty():
            QMessageBox.warning(self.iface.mainWindow(), "Buffer", "A geometria dissolvida não pôde ser corrigida.")
            return
        dissolved.convertToMultiType()

        output_memory = QgsVectorLayer("MultiPolygon?crs=EPSG:31982", "APP", "memory")
        feature = QgsFeature(output_memory.fields())
        feature.setGeometry(dissolved)
        output_memory.dataProvider().addFeatures([feature])
        output_memory.updateExtents()

        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "ESRI Shapefile"
        options.fileEncoding = "UTF-8"
        options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteFile
        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            output_memory, path, project.transformContext(), options
        )
        if result[0] != QgsVectorFileWriter.NoError:
            QMessageBox.critical(
                self.iface.mainWindow(), "Erro ao salvar Buffer", result[1] or "Não foi possível gravar o Shapefile APP."
            )
            return

        output_layer = QgsVectorLayer(path, "APP", "ogr")
        if not output_layer.isValid():
            QMessageBox.critical(
                self.iface.mainWindow(), "Erro ao abrir Buffer", "O Shapefile foi criado, mas não pôde ser aberto no QGIS."
            )
            return
        self._apply_symbology(
            output_layer,
            {"geometry": "Polygon", "color": "0,255,0,255"},
        )
        project.addMapLayer(output_layer)
        self.iface.setActiveLayer(output_layer)
        self.iface.messageBar().pushSuccess(
            "Ferramentas Ambientais",
            f"Buffer dissolvido salvo como APP em EPSG:31982, com contorno verde de 0,5 mm e sem preenchimento: {len(selected)} camada(s) processada(s).",
        )

    @staticmethod
    def _apply_symbology(layer, cfg):
        color = cfg["color"]
        geometry = cfg["geometry"]
        if geometry == "Polygon":
            symbol = QgsFillSymbol.createSimple({
                "style": "no",
                "outline_style": "solid",
                "outline_color": color,
                "outline_width": "0.5",
                "outline_width_unit": "MM",
                "joinstyle": "round",
            })
        elif geometry == "LineString":
            symbol = QgsLineSymbol.createSimple({
                "line_color": color,
                "line_width": "0.5",
                "line_width_unit": "MM",
                "line_style": "solid",
                "joinstyle": "round",
            })
        else:
            symbol = QgsMarkerSymbol.createSimple({
                "name": "circle",
                "color": color,
                "outline_color": color,
                "outline_style": "solid",
                "size": "2",
                "size_unit": "MM",
            })
        layer.renderer().setSymbol(symbol)
        layer.triggerRepaint()

    @staticmethod
    def _apply_deforestation_labels(layer):
        """Rotula polígonos com a área em hectares, posicionando externamente."""
        settings = QgsPalLayerSettings()
        settings.fieldName = "'Área ' || \"area\" || ' ha'"
        settings.isExpression = True
        settings.placement = QgsPalLayerSettings.OutsidePolygons
        settings.dist = 2
        settings.distUnits = QgsUnitTypes.RenderMillimeters

        text_format = QgsTextFormat()
        text_format.setFont(QFont("Arial"))
        text_format.setSize(12)
        text_format.setSizeUnit(QgsUnitTypes.RenderPoints)

        buffer = QgsTextBufferSettings()
        buffer.setEnabled(True)
        buffer.setSize(1)
        buffer.setSizeUnit(QgsUnitTypes.RenderMillimeters)
        buffer.setColor(QColor("white"))
        text_format.setBuffer(buffer)
        settings.setFormat(text_format)

        layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
        layer.setLabelsEnabled(True)

    def _connect_measurement_updates(self, layer):
        """Atualiza área, perímetro ou comprimento ao criar/alterar geometrias."""
        layer.featureAdded.connect(
            lambda fid, lyr=layer: self._schedule_measurements(lyr, fid)
        )
        layer.geometryChanged.connect(
            lambda fid, geom, lyr=layer: self._schedule_measurements(lyr, fid)
        )

    def _schedule_measurements(self, layer, fid):
        QTimer.singleShot(
            0, lambda lyr=layer, feature_id=fid: self._update_measurements(lyr, feature_id)
        )

    def _update_measurements(self, layer, fid):
        if not self._live_source(layer) or fid in self._updating:
            return
        feature = layer.getFeature(fid)
        if not feature.isValid() or feature.geometry().isNull() or feature.geometry().isEmpty():
            return

        project = QgsProject.instance()
        measure = QgsDistanceArea()
        measure.setSourceCrs(layer.crs(), project.transformContext())
        ellipsoid = project.ellipsoid()
        if not ellipsoid or ellipsoid == "NONE":
            ellipsoid = layer.crs().ellipsoidAcronym()
        if ellipsoid and ellipsoid != "NONE":
            measure.setEllipsoid(ellipsoid)

        values = {}
        area_idx = layer.fields().indexFromName("area")
        perimeter_idx = layer.fields().indexFromName("Perimetro")
        length_idx = layer.fields().indexFromName("Compriment")

        if area_idx >= 0:
            square_meters = measure.measureArea(feature.geometry())
            hectares = measure.convertAreaMeasurement(square_meters, QgsUnitTypes.AreaHectares)
            values[area_idx] = round(hectares, 2)
        if perimeter_idx >= 0:
            perimeter = measure.measurePerimeter(feature.geometry())
            meters = measure.convertLengthMeasurement(perimeter, QgsUnitTypes.DistanceMeters)
            values[perimeter_idx] = round(meters, 2)
        if length_idx >= 0:
            length = measure.measureLength(feature.geometry())
            meters = measure.convertLengthMeasurement(length, QgsUnitTypes.DistanceMeters)
            values[length_idx] = round(meters, 2)

        self._updating.add(fid)
        try:
            for field_idx, value in values.items():
                layer.changeAttributeValue(fid, field_idx, value)
        finally:
            self._updating.discard(fid)
