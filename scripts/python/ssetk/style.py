# -*- coding: utf-8 -*-
"""ランチャーと見た目をそろえたウィンドウの部品。"""
import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

ACCENT = "#F2A33A"

STYLE = """
QDialog#ssetkWindow { background: #2B2B2B; }
#ssetkWindow QLabel { color: #A8A8A8; background: transparent; }
#ssetkWindow QLabel#caption { color: #7E7E7E; font-weight: bold; }
#ssetkWindow QLabel#strong { color: #F0F0F0; font-weight: bold; }
#ssetkWindow QLabel#accent { color: %(accent)s; }
#ssetkWindow QLabel#warning { color: #F07F6A; }
#ssetkWindow QCheckBox { color: #DADADA; background: transparent; }
#ssetkWindow QPushButton {
    background: #363636; border: 1px solid #444444; border-radius: 6px;
    color: #D8D8D8; padding: 6px 12px;
}
#ssetkWindow QPushButton:hover { background: #444444; border-color: %(accent)s; }
#ssetkWindow QPushButton:disabled { color: #5C5C5C; background: #2F2F2F; border-color: #3A3A3A; }
#ssetkWindow QPushButton#primary {
    background: %(accent)s; border-color: %(accent)s; color: #1F1F1F; font-weight: bold;
}
#ssetkWindow QPushButton#primary:hover { background: #FFB95C; }
#ssetkWindow QPushButton#primary:disabled { background: #4A4033; border-color: #4A4033; color: #8A8A8A; }
#ssetkWindow QPushButton#chip {
    background: #363636; border: 1px solid #363636; border-radius: 10px;
    color: #BDBDBD; padding: 3px 10px;
}
#ssetkWindow QPushButton#chip:hover { border-color: #666666; }
#ssetkWindow QPushButton#chip:checked { background: #4A4033; border-color: %(accent)s; color: #FFFFFF; }
#ssetkWindow QLineEdit, #ssetkWindow QSpinBox, #ssetkWindow QPlainTextEdit {
    background: #1F1F1F; border: 1px solid #3C3C3C; border-radius: 6px;
    color: #EDEDED; padding: 4px 6px;
}
#ssetkWindow QLineEdit:focus, #ssetkWindow QSpinBox:focus { border-color: %(accent)s; }
#ssetkWindow QSpinBox:disabled { color: #5C5C5C; }
#ssetkWindow QComboBox {
    background: #363636; border: 1px solid #444444; border-radius: 6px;
    color: #D8D8D8; padding: 4px 8px;
}
#ssetkWindow QComboBox:hover { border-color: %(accent)s; }
#ssetkWindow QComboBox:disabled { color: #5C5C5C; background: #2F2F2F; border-color: #3A3A3A; }
#ssetkWindow QListWidget, #ssetkWindow QScrollArea {
    background: #232323; border: 1px solid #3A3A3A; border-radius: 6px;
    outline: none; color: #DADADA;
}
#ssetkWindow QListWidget::item { border-radius: 4px; padding: 3px; }
#ssetkWindow QListWidget::item:hover { background: #303030; }
#ssetkWindow QListWidget::item:selected { background: #4A4033; color: #FFFFFF; }
#ssetkWindow QWidget#rows { background: #232323; }
#ssetkWindow QWidget#takeRow { background: transparent; }
#ssetkWindow QFrame#card { background: #2E2E2E; border: 1px solid #3A3A3A; border-radius: 6px; }
""" % {"accent": ACCENT}


def px(value):
    """画面の拡大率に合わせたピクセル数。"""
    return int(hou.ui.scaledSize(value))


class Window(QtWidgets.QDialog):
    """共通の見た目のウィンドウ。中身は self.body に足す。"""

    def __init__(self, title, width, height, parent=None):
        super(Window, self).__init__(parent)
        self.setObjectName("ssetkWindow")
        self.setWindowTitle("SSE  " + title)
        self.setStyleSheet(STYLE)
        self.resize(px(width), px(height))
        self.body = QtWidgets.QVBoxLayout(self)
        self.body.setContentsMargins(px(12), px(12), px(12), px(12))
        self.body.setSpacing(px(8))


def label(text="", name=None):
    widget = QtWidgets.QLabel(text)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, function, name=None):
    widget = QtWidgets.QPushButton(text)
    if name:
        widget.setObjectName(name)
    widget.setAutoDefault(False)
    widget.clicked.connect(lambda *_: function())
    return widget


def row(*widgets, **options):
    """横に並べる。stretch=True なら右側を空ける。"""
    layout = QtWidgets.QHBoxLayout()
    layout.setSpacing(px(6))
    for widget in widgets:
        layout.addWidget(widget)
    if options.get("stretch", True):
        layout.addStretch(1)
    return layout


def plain_icon(pixmap):
    """選択中も色がかぶらないアイコン。"""
    icon = QtGui.QIcon(pixmap)
    icon.addPixmap(pixmap, QtGui.QIcon.Selected)
    return icon


class ElidedLabel(QtWidgets.QLabel):
    """入りきらない文字の途中を「…」にする。全文はツールチップに出す。"""

    def __init__(self, text="", name=None):
        super(ElidedLabel, self).__init__()
        if name:
            self.setObjectName(name)
        self.setTextFormat(QtCore.Qt.PlainText)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.set_full_text(text)

    def set_full_text(self, text):
        self.full_text = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event):
        super(ElidedLabel, self).resizeEvent(event)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(
            self.full_text, QtCore.Qt.ElideMiddle, max(self.width(), 1)))
