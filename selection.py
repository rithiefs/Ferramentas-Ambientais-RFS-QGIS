"""Controles compartilhados para marcar registros sem perder a seleção ao pesquisar."""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLabel


class Marks(QWidget):
    def __init__(self, tree, callback, feminine=False):
        super().__init__()
        self.tree = tree
        self.callback = callback
        self.values = set()
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        self.count = QLabel()
        self.count.setObjectName("status")
        line.addWidget(self.count)
        line.addStretch()
        self.buttons = []
        for label, mode in (("Selecionar todas" if feminine else "Selecionar todos", "all"),
                            ("Marcar resultados", "visible"), ("Limpar seleção", "clear")):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, m=mode: self.mark(m))
            line.addWidget(button)
            self.buttons.append(button)
        self.buttons[0].setToolTip("Inclui todas as linhas da lista atual, mesmo fora da pesquisa.")
        self.buttons[1].setToolTip("Acrescenta somente os resultados visíveis da pesquisa.")
        self.tree.itemChanged.connect(self.changed)

    def row(self, item, token):
        item.setData(0, Qt.UserRole + 2, token)
        item.setCheckState(0, Qt.Checked if token in self.values else Qt.Unchecked)

    def changed(self, item, column):
        if column != 0:
            return
        token = item.data(0, Qt.UserRole + 2)
        if token is None or item.data(0, Qt.CheckStateRole) is None:
            return
        if item.checkState(0) == Qt.Checked:
            self.values.add(token)
        else:
            self.values.discard(token)
        self.update_count()

    def mark(self, mode):
        if mode == "clear":
            self.values.clear()
        old = self.tree.blockSignals(True)
        try:
            for i in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(i)
                if mode == "visible" and item.isHidden():
                    continue
                if mode != "clear":
                    self.values.add(item.data(0, Qt.UserRole + 2))
                item.setCheckState(0, Qt.Unchecked if mode == "clear" else Qt.Checked)
        finally:
            self.tree.blockSignals(old)
        self.update_count()

    def update_count(self):
        n = len(self.values)
        self.count.setText(f"Seleção: {n}")
        self.buttons[-1].setEnabled(bool(n))
        self.callback(n)
