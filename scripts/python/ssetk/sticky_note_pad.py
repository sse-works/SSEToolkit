# -*- coding: utf-8 -*-
"""
Sticky Note Pad

文章、文字サイズ、色を決めて、選択ノードの上にSticky Noteを作る。
"""
import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import notes

_dialog = None


class ColorButton(QtWidgets.QPushButton):
    """押すと色を選べるボタン。"""

    def __init__(self, color):
        super(ColorButton, self).__init__()
        self.setFixedWidth(70)
        self.clicked.connect(self.choose)
        self.set_color(color)

    def set_color(self, color):
        self.color = color
        pixmap = QtGui.QPixmap(30, 30)
        pixmap.fill(color)
        self.setIcon(QtGui.QIcon(pixmap))

    def choose(self):
        color = QtWidgets.QColorDialog.getColor(self.color, self)
        if color.isValid():
            self.set_color(color)

    def hou_color(self):
        return hou.Color(self.color.redF(), self.color.greenF(), self.color.blueF())


class StickyNotePad(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(StickyNotePad, self).__init__(parent)
        self.setWindowTitle("Sticky Note Pad")

        self.text_edit = QtWidgets.QTextEdit()
        self.text_edit.setAcceptRichText(False)
        self.hide_background = QtWidgets.QCheckBox("Hide Background")
        self.font_size = QtWidgets.QDoubleSpinBox()
        self.font_size.setRange(0.5, 100.0)
        self.font_size.setDecimals(1)
        self.font_size.setValue(2.0)
        self.background_color = ColorButton(QtGui.QColor(82, 82, 82))
        self.text_color = ColorButton(QtGui.QColor(214, 214, 214))

        form = QtWidgets.QFormLayout()
        form.addRow("Font Size", self.font_size)
        form.addRow("Background Color", self.background_color)
        form.addRow("Text Color", self.text_color)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.text_edit)
        layout.addWidget(self.hide_background)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def accept(self):
        nodes = hou.selectedNodes()
        if not nodes:
            hou.ui.displayMessage("ノードを選択してください", title="Sticky Note Pad")
            return

        text = self.text_edit.toPlainText()
        scale = self.font_size.value()
        lines = text.split("\n")
        # 全角は半角の2倍の幅で数える
        columns = max(sum(1 if ord(c) < 256 else 2 for c in line) for line in lines)
        size = (max(columns, 4) * scale * 0.55, len(lines) * scale * 1.5)
        with hou.undos.group("Sticky Note Pad"):
            note = notes.create(nodes, text, scale, size)
            note.setTextColor(self.text_color.hou_color())
            note.setColor(self.background_color.hou_color())
            note.setDrawBackground(not self.hide_background.isChecked())
        super(StickyNotePad, self).accept()


def show():
    global _dialog
    if _dialog is None:
        _dialog = StickyNotePad(hou.qt.mainWindow())
    _dialog.show()
    _dialog.raise_()
    _dialog.activateWindow()
    return _dialog
