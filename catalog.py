"""Catálogo do Paraná. Não edita as bases nem remove camadas do projeto."""
import os
import unicodedata
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QListView, QAbstractItemView, QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QHeaderView,
)
from qgis.core import (
    QgsProject, QgsVectorLayer, QgsDataSourceUri, QgsFillSymbol,
    QgsSingleSymbolRenderer, QgsFeatureRequest, QgsCoordinateTransform,
)

from .selection import Marks
from .parana import GROUP, at_root
KEY = "ambiental/catalog"
MENU = """
QMenu {background:#fff; color:#173b3a; border:1px solid #bed3cf; padding:6px}
QMenu::item {padding:8px 28px 8px 32px; border-radius:4px}
QMenu::item:selected {background:#dff4ec; color:#005947}
QMenu::separator {height:1px; background:#dbe6e3; margin:6px}
"""
STYLE = """
QDialog#ambient {background:#f3f7f6}
QLabel,QCheckBox {color:#183c39; background:transparent}
QLabel#banner {background:#103e3a; color:white; border-radius:9px; padding:15px}
QLabel#status {color:#176659; font-weight:bold}
QLineEdit,QComboBox,QTreeWidget,QScrollArea {
 background:white; color:#173834; border:1px solid #cadbd6; border-radius:6px;
 selection-background-color:#08755e; selection-color:white}
QLineEdit,QComboBox {padding:6px 8px}
QLineEdit:focus,QComboBox:focus {border:1px solid #00866a}
QComboBox QAbstractItemView {background:white;color:#173834;selection-background-color:#08755e;selection-color:white}
QHeaderView::section {background:#e1efeb; color:#21524b; padding:8px; border:none; font-weight:bold}
QTreeWidget {alternate-background-color:#f5faf8; outline:0}
QTreeWidget::item {padding:6px 2px}
QTreeWidget::item:selected {background:#ccece2; color:#074739}
QPushButton {background:white; color:#164f46; border:1px solid #b8d2cb; padding:8px 14px; border-radius:6px; font-weight:bold}
QPushButton:hover {background:#e1f3ee}
QPushButton#primary {background:#006c58; color:white; border:1px solid #006c58}
QPushButton#primary:hover {background:#005347}
QPushButton:disabled,QPushButton#primary:disabled {background:#e7eeec;color:#677d78;border-color:#dbe5e2}
QWidget#rows {background:white}
QCheckBox::indicator {width:16px; height:16px; border:2px solid #68948b; border-radius:4px; background:white}
QCheckBox::indicator:checked {background:#00715c; border:2px solid #005345}
"""


def decorate(dialog, layout, title, tag):
    dialog.setObjectName("ambient")
    dialog.setStyleSheet(STYLE)
    layout.setContentsMargins(18, 18, 18, 16)
    layout.setSpacing(11)
    label = QLabel(f'<span style="color:#9be1ca;font-weight:bold">{tag}</span>'
                   f'<br><span style="font-size:16pt;font-weight:bold">{title}</span>')
    label.setObjectName("banner")
    layout.addWidget(label)


def normalized(value):
    return " ".join("".join(c for c in unicodedata.normalize("NFD", str(value).casefold())
                            if not unicodedata.combining(c)).split())


# Índices da lista de serviços da versão 1.20. Curitiba e Guarapuava são distintas.
REMOTE = ("national", "state", "federal", "curitiba", "state_rppn",
          "fed_rppn", "aresur", "indigenous", "quilombo", "faxinais")
LOCAL = ("cnuc", "fed", "pr", "gua", "private")
LABELS = {
    "pr": ("Estadual", "nome_uc", "municipio"),
    "fed": ("Federal", "NomeUC", None),
    "gua": ("Guarapuava", "NOME_UC1", None),
    "private": ("RPPN • ICMBio", "nome", "municipio"),
    "extra": ("CNUC • PR", "NOM_UC", "MUN"),
    "cnuc": ("CNUC • PR", "NOM_UC", "MUN"),
}
# Correspondências revisadas para UNC_21_BR_CEM_V2. Ao atualizar, revisar IDs.
MATCHES = {
    "pr": (97457,97471,97488,273651,273667,300285,300300,300316,300330,
           300355,300390,300418,300433,300597,300633,112079,112111),
    "fed": (97294,97442,97503,97521,300256,300370,300404,300447,300498,
            300543,300616,111942,112021),
    "private": (300529,),
}
BASE = ("pr", "fed", "private", "gua", "extra")
MORE = ("curitiba", "state_rppn") + REMOTE[6:]
# Cada fonte tem uma única entrada. Os atalhos conservam as combinações anteriores.
OPTIONS = (
    ("CONJUNTOS", (
        ("Bases locais do Paraná", BASE, "Cinco camadas offline. O CNUC complementa as bases estaduais, federais, municipais e de reservas privadas."),
        ("Bases locais e serviços complementares", BASE + MORE, "Inclui Curitiba, RPPNs estaduais e territórios tradicionais. A tabela mostra os registros locais."),
        ("IAT e parceiros • serviços online e Guarapuava", REMOTE[1:] + ("gua",), "Nove serviços online e a base municipal de Guarapuava. Só a base local aparece na tabela."),
        ("Territórios tradicionais • online", REMOTE[6:], "ARESUR, terras indígenas, territórios quilombolas e faxinais do CAR. Os cadastros têm cobertura parcial."),
    )),
    ("CAMADAS LOCAIS  •  SEM INTERNET", (
        ("UCs estaduais • IAT", ("pr",), "Unidades estaduais do Paraná. Consulte o nome da unidade e os municípios informados pelo IAT."),
        ("UCs federais • dezembro de 2022", ("fed",), "Unidades federais com abrangência no Paraná. Os limites podem incluir áreas em estados vizinhos."),
        ("RPPNs federais • ICMBio", ("private",), "Reservas Particulares do Patrimônio Natural do arquivo do ICMBio para o Paraná."),
        ("UC municipal • Guarapuava", ("gua",), "Parque Natural Municipal das Araucárias. O limite nesta base é esquemático."),
        ("CNUC • complemento das bases locais", ("extra",), "Apenas os registros do Paraná sem correspondência nas demais bases locais. Inclui a APA Iguaçu."),
        ("CNUC • Paraná completo para conferência", ("cnuc",), "Todos os registros do Paraná no arquivo local, inclusive os que coincidem com outras bases."),
    )),
    ("SERVIÇOS ONLINE  •  REQUEREM INTERNET", (
        ("UCs estaduais • IAT", ("state",), "Limites das unidades estaduais publicados pelo Instituto Água e Terra no GeoPR."),
        ("UCs federais • IAT", ("federal",), "Unidades de conservação federais disponíveis no serviço do IAT para o Paraná."),
        ("UCs municipais • Curitiba / IPPUC", ("curitiba",), "Unidades municipais de Curitiba. Para Guarapuava, escolha a camada municipal local."),
        ("RPPNs estaduais • IAT", ("state_rppn",), "Reservas Particulares do Patrimônio Natural de âmbito estadual cadastradas no GeoPR."),
        ("RPPNs federais • IAT", ("fed_rppn",), "Reservas Particulares do Patrimônio Natural de âmbito federal disponíveis no GeoPR."),
        ("ARESUR • Faxinais / IAT", ("aresur",), "Áreas Especiais de Uso Regulamentado associadas a faxinais no Paraná."),
        ("Terras indígenas • FUNAI / IAT", ("indigenous",), "Limites de terras indígenas da FUNAI disponibilizados pelo IAT."),
        ("Territórios quilombolas • INCRA / IAT", ("quilombo",), "Territórios quilombolas do INCRA disponibilizados pelo IAT."),
        ("Faxinais tradicionais • IAT / CAR", ("faxinais",), "Faxinais identificados no Cadastro Ambiental Rural. A cobertura é parcial."),
        ("CNUC • Paraná / MMA e ANEEL", ("national",), "Cadastro Nacional de Unidades de Conservação filtrado para o Paraná. Pode coincidir com outras bases."),
    )),
)


class Catalog(QDialog):
    def __init__(self, iface, remote, local):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.project = QgsProject.instance()
        self.sources = dict(zip(REMOTE, remote))
        self.sources.update(zip(LOCAL, local))
        self.sources["extra"] = ("CNUC — complemento do Paraná",) + local[0][1:]
        self.cache = {}
        self.setWindowTitle("Ferramentas Ambientais • Paraná")
        self.resize(900, 690)
        layout = QVBoxLayout(self)
        decorate(self, layout, "Áreas protegidas e territórios", "PARANÁ    /    CONSULTA AMBIENTAL")
        self.picker = QComboBox()
        self.picker.setAccessibleName("Escolher camada ou conjunto")
        self.picker.setView(QListView())
        self.picker.view().setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.picker.setMaxVisibleItems(12)
        self.picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.picker.setMinimumContentsLength(20)
        self.picker.setStyleSheet("""
            QComboBox {combobox-popup: 0; font-weight:bold}
            QListView::item {padding:6px 10px}
            QListView::item:disabled {background:#e2efeb; color:#195c50}
        """)
        self.entries = {}
        for heading, entries in OPTIONS:
            self.picker.addItem(heading)
            self.picker.model().item(self.picker.count()-1).setFlags(Qt.NoItemFlags)
            for name, keys, note in entries:
                idx = self.picker.count()
                if len(keys) == 1:
                    name += "   ·   " + ("Local" if keys[0] in LABELS else "Online")
                self.entries[idx] = (name, keys, note)
                self.picker.addItem(name)
                self.picker.setItemData(idx, note, Qt.ToolTipRole)
        self.picker.setCurrentIndex(1)
        top = QHBoxLayout()
        top.addWidget(self.picker, 1)
        multiple = QPushButton("Várias camadas…")
        multiple.setAutoDefault(False)
        multiple.clicked.connect(self.pick_sources)
        top.addWidget(multiple)
        layout.addLayout(top)
        self.state = QLabel()
        self.state.setStyleSheet("color:#075e4c; font-weight:bold;")
        layout.addWidget(self.state)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar unidade ou município informado na base local…")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Unidade de conservação", "Origem", "Município"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        header = self.tree.header()
        self.tree.setLayoutDirection(Qt.LeftToRight)
        self.tree.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        header.setSectionsMovable(False)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setMinimumSectionSize(100)
        header.setCascadingSectionResizes(False)
        header.setStretchLastSection(True)
        self.tree.setColumnWidth(0, 406)
        self.tree.setColumnWidth(1, 165)
        self.tree.setColumnWidth(2, 150)
        self.tree.setStyleSheet("""
            QHeaderView::section {border-right:2px solid #68978d; padding:8px 5px}
            QTreeWidget::item {border-right:1px solid #b4cec8; padding:5px 7px}
            QHeaderView::section:hover {background:#c8e5dc}
        """)
        self.tree.setSortingEnabled(True)
        self.tree.sortItems(0, Qt.AscendingOrder)
        self.marks = Marks(self.tree, self.marked, True)
        layout.addWidget(self.marks)
        layout.addWidget(self.tree, 1)
        self.online = QLabel()
        self.online.setWordWrap(True)
        self.online.setAlignment(Qt.AlignCenter)
        self.online.setStyleSheet("background:white; border:1px solid #cadbd6; border-radius:6px; padding:18px;")
        layout.addWidget(self.online, 1)
        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status)
        warning = QLabel("Marque as UCs desejadas ou aplique a fonte inteira sem marcações. A pesquisa mantém a seleção.")
        warning.setWordWrap(True)
        layout.addWidget(warning)
        row = QHBoxLayout()
        layout.addLayout(row)
        def button(text, callback):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(callback)
            row.addWidget(b)
            return b
        self.copy = button("Copiar lista", self.copy_list)
        self.zoom = button("Ver no mapa", self.locate)
        self.zoom.setToolTip("Aproxima o mapa ao limite da unidade escolhida, sem carregar as bases.")
        row.addStretch()
        button("Fechar", self.reject)
        self.apply_button = button("Aplicar ao projeto", self.apply_mode)
        self.apply_button.setObjectName("primary")
        self.picker.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.filter_rows)
        self.tree.itemSelectionChanged.connect(self.selection)
        self.tree.itemDoubleClicked.connect(self.locate)
        self.refresh()

    def marked(self, count):
        if count:
            self.apply_button.setText(f"Adicionar UCs ({count})")
            self.state.setText("UC selecionada" if count == 1 else f"{count} UCs selecionadas nas listas locais")
        else:
            self.update_state()

    def pick_sources(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Escolher camadas")
        dialog.resize(740, 575)
        layout = QVBoxLayout(dialog)
        decorate(dialog, layout, "Adicionar camadas completas", "PARANÁ    /    FONTES")
        tip = QLabel("Esta escolha é independente das UCs marcadas. Fontes de origens diferentes podem se sobrepor. Os serviços online exigem conexão.")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        tree = QTreeWidget()
        tree.setRootIsDecorated(False)
        tree.setAlternatingRowColors(True)
        tree.setHeaderLabels(["Camada", "Situação"])
        tree.setColumnWidth(0, 475)
        submit = QPushButton("Adicionar camadas")
        submit.setObjectName("primary")
        marks = Marks(tree, lambda n: submit.setEnabled(bool(n)), True)
        marks.buttons[1].hide()
        for idx, (name, keys, note) in self.entries.items():
            if len(keys) == 1:
                item = QTreeWidgetItem(tree, [name, self.picker.itemText(idx).split("|")[-1].strip()])
                item.setToolTip(0, note)
                marks.row(item, keys[0])
        marks.update_count()
        layout.addWidget(marks)
        layout.addWidget(tree)
        row = QHBoxLayout()
        local = QPushButton("Todas as UCs locais")
        def select_base():
            marks.mark("clear")
            for i in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(i)
                if item.data(0, Qt.UserRole + 2) in BASE:
                    item.setCheckState(0, Qt.Checked)
        local.clicked.connect(select_base)
        row.addWidget(local)
        row.addStretch()
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(dialog.reject)
        row.addWidget(cancel)
        row.addWidget(submit)
        submit.clicked.connect(dialog.accept)
        layout.addLayout(row)
        if dialog.exec_() == QDialog.Accepted:
            self.apply_mode(tuple(k for k in self.sources if k in marks.values))
        dialog.deleteLater()

    def local_layer(self, key):
        if key in self.cache:
            return self.cache[key]
        name, path, subset, _, _ = self.sources[key]
        layer = QgsVectorLayer(os.path.join(os.path.dirname(__file__), path), name, "ogr")
        if key == "extra":
            for source_key in MATCHES:
                self.local_layer(source_key)
            ids = [str(i) for k, values in MATCHES.items() if k in self.cache for i in values]
            if ids:
                subset += ' AND "ID" NOT IN (' + ",".join(ids) + ')'
        if not layer.isValid() or (subset and not layer.setSubsetString(subset)) or layer.featureCount() == 0:
            return None
        self.cache[key] = layer
        return layer

    def update_state(self):
        root = self.project.layerTreeRoot()
        present, visible = set(), set()
        for layer in self.project.mapLayers().values():
            key = self.identify(layer)
            if not key:
                continue
            if key in LABELS:
                expected = self.local_layer(key)
                if expected is None or layer.subsetString() != expected.subsetString():
                    continue
            elif key == "national":
                if "PR" not in (layer.subsetString() or QgsDataSourceUri(layer.source()).sql() or ""):
                    continue
            elif layer.subsetString():
                continue
            node = root.findLayer(layer.id())
            present.add(key)
            if node and node.isVisible():
                visible.add(key)
        self.picker.blockSignals(True)
        for idx, (name, keys, note) in self.entries.items():
            count = len(present.intersection(keys))
            shown = len(visible.intersection(keys))
            if len(keys) == 1:
                label = ("Já no projeto" if shown else "No projeto · oculta") if count else "Disponível"
            else:
                label = f"{count}/{len(keys)} no projeto"
                if count:
                    label += " · 1 visível" if shown == 1 else f" · {shown} visíveis"
            active = idx == self.picker.currentIndex()
            self.picker.setItemText(idx, ("✓  " if active else "") + name + "    |    " + label)
            self.picker.setItemData(idx, QColor("#086852" if count else "#173834"), Qt.ForegroundRole)
            if active:
                self.state.setText(("Camada selecionada" if len(keys)==1 else "Conjunto selecionado") + "   •   " + label)
                self.apply_button.setText("Reexibir no mapa" if count == len(keys) and shown < count else
                                          "Reaplicar" if count == len(keys) else "Aplicar ao projeto")
        self.picker.blockSignals(False)

    def refresh(self, *args):
        _, self.keys, note = self.entries[self.picker.currentIndex()]
        local = any(k in LABELS for k in self.keys)
        self.tree.setVisible(local)
        self.search.setVisible(local)
        self.online.setVisible(not local)
        self.online.setText("<b>Consulta online</b><br><br>" +
                            "<br>".join(self.sources[k][0] for k in self.keys if k in REMOTE) +
                            "<br><br>Após aplicar, abra a tabela de atributos da camada no QGIS.")
        self.note.setText(note)
        self.tree.blockSignals(True)
        self.tree.clear()
        self.search.clear()
        self.tree.setSortingEnabled(False)
        self.errors = []
        for key in self.keys:
            if key not in LABELS:
                continue
            layer = self.local_layer(key)
            if layer is None:
                self.errors.append(self.sources[key][0])
                continue
            origin, field, city = LABELS[key]
            request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
            fields = [field] + ([city] if city else [])
            if key in ("extra", "cnuc"):
                fields.append("CATEG")
            request.setSubsetOfAttributes(fields, layer.fields())
            for f in layer.getFeatures(request):
                name = " ".join(str(f[field]).split())
                town = "Guarapuava" if key == "gua" else str(f[city]) if city else ""
                if normalized(town) in ("null", "none", ""):
                    town = "—"
                town = " ".join(town.split())
                if key in ("extra", "cnuc"):
                    name = str(f["CATEG"]) + " " + name
                item = QTreeWidgetItem(self.tree, [name, origin, town])
                item.setData(0, Qt.UserRole, (key, f.id()))
                item.setData(1, Qt.UserRole, normalized(" ".join([name, origin, town])))
                self.marks.row(item, (key, f.id()))
                for col in range(3):
                    item.setToolTip(col, item.text(col))
        self.tree.setSortingEnabled(True)
        self.tree.blockSignals(False)
        self.marks.setVisible(local or bool(self.marks.values))
        for b in self.marks.buttons[:2]:
            b.setEnabled(local)
        if self.marks.values:
            self.update_state()
        self.marks.update_count()
        self.search.setEnabled(bool(self.tree.topLevelItemCount()))
        self.filter_rows()

    def visible(self):
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if not item.isHidden():
                yield item

    def selection(self):
        self.zoom.setEnabled(bool(self.tree.selectedItems()))

    def filter_rows(self, *args):
        term = normalized(self.search.text())
        self.tree.clearSelection()
        total = self.tree.topLevelItemCount()
        for i in range(total):
            item = self.tree.topLevelItem(i)
            item.setHidden(term not in item.data(1, Qt.UserRole))
        n = sum(1 for _ in self.visible())
        self.copy.setEnabled(bool(n))
        self.selection()
        info = f"{n} de {total} registros locais" if total else "Sem registros locais neste modo"
        self.status.setText(info if total else "O serviço online requer conexão com a internet.")
        if getattr(self, "errors", []):
            self.status.setText("Indisponível: " + ", ".join(self.errors))

    def copy_list(self):
        rows = ["Unidade de conservação\tOrigem\tMunicípio"]
        rows.extend("\t".join(item.text(c) for c in range(3)) for item in self.visible())
        QApplication.clipboard().setText("\n".join(rows))
        self.status.setText(f"{len(rows)-1} registros copiados para colar em uma planilha.")

    def locate(self, *args):
        if not self.tree.selectedItems():
            return
        key, fid = self.tree.selectedItems()[0].data(0, Qt.UserRole)
        layer = self.cache[key]
        try:
            canvas = self.iface.mapCanvas()
            geom = layer.getFeature(fid).geometry()
            if geom.isEmpty():
                raise ValueError("Geometria vazia")
            transform = QgsCoordinateTransform(layer.crs(), canvas.mapSettings().destinationCrs(), self.project)
            extent = transform.transformBoundingBox(geom.boundingBox())
            extent.scale(1.35)
            canvas.setExtent(extent)
            canvas.refresh()
            canvas.flashGeometries([geom], layer.crs())
            self.accept()
        except Exception as exc:
            self.status.setText("Falha ao localizar a unidade. " + str(exc))

    def identify(self, layer):
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            return None
        if layer.providerType() == "ogr":
            path = os.path.normcase(os.path.realpath(layer.source().split("|")[0]))
            for key in LOCAL:
                expected = os.path.join(os.path.dirname(__file__), self.sources[key][1])
                if path == os.path.normcase(os.path.realpath(expected)):
                    if key == "cnuc" and "NOT IN" in layer.subsetString().upper():
                        return "extra"
                    return key
        if layer.providerType() == "arcgisfeatureserver":
            url = QgsDataSourceUri(layer.source()).param("url").rstrip("/")
            return next((k for k in REMOTE if self.sources[k][1] == url), None)
        return None

    def apply_mode(self, sources=None):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.load(sources if isinstance(sources, tuple) else None)
        except Exception as exc:
            self.status.setText("Falha na consulta. " + str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def load(self, sources=None):
        root = self.project.layerTreeRoot()
        group = root.findGroup(GROUP)
        existing = [(self.identify(l), l) for l in self.project.mapLayers().values()]
        selected, failed = {}, []
        created = 0
        requested = {}
        if sources is None:
            for k, fid in self.marks.values:
                requested.setdefault(k, set()).add(fid)
        keys = sources or (tuple(k for k in self.sources if k in requested) if requested else self.keys)
        choice = len(keys) == 1 or sources is not None
        for key in keys:
            name, location, *style = self.sources[key]
            try:
                source = self.local_layer(key) if key in LABELS else None
                if key in LABELS and source is None:
                    failed.append(name)
                    continue
                partial = key in requested and len(requested[key]) != source.featureCount()
                if partial:
                    source = source.clone()
                    predicate = "FID IN (" + ",".join(str(int(f)) for f in sorted(requested[key])) + ")"
                    if source.subsetString():
                        predicate = "(" + source.subsetString() + ") AND " + predicate
                    if not source.setSubsetString(predicate) or source.featureCount() != len(requested[key]):
                        failed.append(name)
                        continue
                def matches(pair):
                    k, candidate = pair
                    if k != key:
                        return False
                    if source is not None:
                        return candidate.subsetString() == source.subsetString()
                    if key == "national":
                        return "PR" in (candidate.subsetString() or QgsDataSourceUri(candidate.source()).sql())
                    return not candidate.subsetString()
                candidates = [l for k,l in existing if matches((k,l))]
                if candidates:
                    layer = candidates[0]
                else:
                    if source is not None:
                        layer = source.clone()
                        layer.setName({
                            "cnuc":"CNUC • Paraná (conferência)",
                            "extra":"CNUC • Complemento",
                            "gua":"UC municipal • Guarapuava",
                            "pr":"UCs estaduais • IAT",
                            "fed":"UCs federais • 2022",
                            "private":"RPPNs • ICMBio",
                        }[key])
                        if partial:
                            suffix = str(next(source.getFeatures())[LABELS[key][1]]) if len(requested[key]) == 1 else str(len(requested[key])) + " UCs"
                            layer.setName(layer.name() + " • " + suffix)
                    else:
                        uri = QgsDataSourceUri()
                        uri.setParam("url", location)
                        if key == "national":
                            uri.setSrid("EPSG:4674")
                            uri.setSql('"uf" = \'PR\'')
                        layer = QgsVectorLayer(uri.uri(False), name, "arcgisfeatureserver")
                    if not layer.isValid() or (source is not None and layer.subsetString() != source.subsetString()):
                        failed.append(name)
                        continue
                    symbol = QgsFillSymbol.createSimple({
                        "style":"solid", "color":style[-2], "outline_style":"solid",
                        "outline_color":style[-1], "outline_width":"0.45",
                        "outline_width_unit":"MM", "joinstyle":"round"})
                    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
                    layer.setCustomProperty(KEY, key)
                    at_root(self.project, layer)
                    created += 1
                selected[key] = layer.id()
            except Exception:
                failed.append(name)
        if selected:
            # Migra as entradas antigas, preservando as camadas alheias ao catálogo.
            if group is not None:
                for node in list(group.findLayers()):
                    layer = node.layer()
                    key = self.identify(layer)
                    known = key and (layer.customProperty(KEY, "") or layer.name() == self.sources[key][0])
                    if known or (layer is not None and layer.name() in ("Embargos IBAMA — Paraná", "Áreas Embargadas IAT (WMS)")):
                        at_root(self.project, layer, node.isVisible())
            for key, layer in existing:
                if not key or layer.id() in selected.values():
                    continue
                if not (layer.customProperty(KEY, "") or layer.name() == self.sources[key][0]):
                    continue
                node = root.findLayer(layer.id())
                alternatives = (("state","pr"), ("federal","fed"), ("fed_rppn","private"), ("national","cnuc","extra"))
                duplicate = any(key in pair and any(k in selected for k in pair) for pair in alternatives)
                if node and node.parent() == root and (duplicate or key in selected or (not choice and not failed) or (requested and not failed and key in LABELS)):
                    node.setItemVisibilityChecked(False)
            for lid in selected.values():
                at_root(self.project, self.project.mapLayer(lid))
            self.iface.mapCanvas().refresh()
        msg = f"Camadas adicionadas: {created}   •   Reutilizadas: {len(selected)-created}"
        if failed:
            msg += ". Confira a visibilidade das bases anteriores. Falha em " + ", ".join(failed)
        self.update_state()
        if self.marks.values:
            self.marked(len(self.marks.values))
        self.status.setText(msg)
