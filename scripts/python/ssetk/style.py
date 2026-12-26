# -*- coding: utf-8 -*-
"""ランチャーと見た目をそろえたウィンドウの部品。"""
import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

ACCENT = "#F2A33A"
WARNING = "#F07F6A"

STYLE = """
QDialog#ssetkWindow { background: #2B2B2B; }
#ssetkWindow QLabel { color: #A8A8A8; background: transparent; }
#ssetkWindow QLabel#caption { color: #7E7E7E; font-weight: bold; }
#ssetkWindow QLabel#hint { color: #7E7E7E; }
#ssetkWindow QLabel#strong { color: #F0F0F0; font-weight: bold; }
#ssetkWindow QLabel#accent { color: %(accent)s; }
#ssetkWindow QLabel#warning { color: %(warning)s; }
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
#ssetkWindow QPushButton#segment { border-radius: 0; border-left-width: 0; padding: 4px 8px; }
#ssetkWindow QPushButton#segment[edge="left"], #ssetkWindow QPushButton#segment[edge="only"] {
    border-left-width: 1px; border-top-left-radius: 6px; border-bottom-left-radius: 6px;
}
#ssetkWindow QPushButton#segment[edge="right"], #ssetkWindow QPushButton#segment[edge="only"] {
    border-top-right-radius: 6px; border-bottom-right-radius: 6px;
}
#ssetkWindow QPushButton#segment:hover { border-color: #444444; }
#ssetkWindow QPushButton#segment:checked {
    background: #4A4033; color: #FFFFFF; border-bottom: 2px solid %(accent)s;
}
#ssetkWindow QPushButton#language {
    background: transparent; border: none; color: #7E7E7E; padding: 2px 5px;
}
#ssetkWindow QPushButton#language:hover { color: #FFFFFF; }
#ssetkWindow QPushButton#language:checked { color: %(accent)s; }
#ssetkWindow QTableWidget {
    background: #232323; border: 1px solid #3A3A3A; border-radius: 6px; color: #DADADA;
}
#ssetkWindow QTableWidget::item { padding: 0px 6px; }
#ssetkWindow QHeaderView, #ssetkWindow QHeaderView::section {
    background: #232323; border: none; color: #7E7E7E; padding: 3px 6px;
}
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
#ssetkWindow QListWidget, #ssetkWindow QListView#types, #ssetkWindow QScrollArea {
    background: #232323; border: 1px solid #3A3A3A; border-radius: 6px;
    outline: none; color: #DADADA;
}
#ssetkWindow QListWidget::item, #ssetkWindow QListView#types::item { border-radius: 4px; padding: 3px; }
#ssetkWindow QListWidget::item:hover, #ssetkWindow QListView#types::item:hover { background: #303030; }
#ssetkWindow QListWidget::item:selected, #ssetkWindow QListView#types::item:selected {
    background: #4A4033; color: #FFFFFF;
}
#ssetkWindow QListView#types::item:disabled { background: transparent; color: #7E7E7E; }
#ssetkWindow QWidget#rows { background: #232323; }
#ssetkWindow QScrollArea#plain, #ssetkWindow QWidget#plain { background: transparent; border: none; }
#ssetkWindow QWidget#takeRow { background: transparent; }
#ssetkWindow QGroupBox {
    border: 1px solid #555555; border-radius: 2px; margin-top: 10px; padding: 8px 4px 2px 4px;
    color: #F0F0F0; font-weight: bold;
}
#ssetkWindow QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0px 4px; }
#ssetkWindow QRadioButton { color: #DADADA; background: transparent; }
#ssetkWindow QDoubleSpinBox {
    background: #1F1F1F; border: 1px solid #3C3C3C; border-radius: 6px; color: #EDEDED; padding: 4px 6px;
}
#ssetkWindow QDoubleSpinBox:focus { border-color: %(accent)s; }
#ssetkWindow QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #444444; }
#ssetkWindow QSlider::sub-page:horizontal { border-radius: 2px; background: %(accent)s; }
#ssetkWindow QSlider::handle:horizontal {
    width: 10px; margin: -6px 0px; border-radius: 7px; background: #DDDDDD; border: 2px solid %(accent)s;
}
#ssetkWindow QFrame#card { background: #2E2E2E; border: 1px solid #3A3A3A; border-radius: 6px; }
""" % {"accent": ACCENT, "warning": WARNING}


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


def swatch(color, function, height=26):
    """色見本のボタン。colorは QColor。"""
    widget = button("", function)
    widget.setFixedHeight(px(height))
    widget.setToolTip(color.name())
    widget.setStyleSheet(
        "QPushButton { background: %s; border: 2px solid #2B2B2B; border-radius: 5px; }"
        "QPushButton:hover, QPushButton:checked { border-color: #FFFFFF; }" % color.name())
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


def segments(labels, checked, function, name="segment"):
    """1つだけ選べる、つながったボタン。(QButtonGroup, レイアウト) を返す。"""
    group = QtWidgets.QButtonGroup()
    layout = QtWidgets.QHBoxLayout()
    layout.setSpacing(0)
    last = len(labels) - 1
    for i, text in enumerate(labels):
        widget = button(text, lambda i=i: function(i), name)
        widget.setCheckable(True)
        widget.setChecked(i == checked)
        widget.setProperty("edge", "only" if last == 0 else {0: "left", last: "right"}.get(i, ""))
        group.addButton(widget, i)
        layout.addWidget(widget, 1 if name == "segment" else 0)
    return group, layout


class FormArea(QtWidgets.QScrollArea):
    """画面が低いときだけスクロールする入れ物。中身は self.body に足す。"""

    def __init__(self):
        super(FormArea, self).__init__()
        content = QtWidgets.QWidget()
        for widget in (self, content):
            widget.setObjectName("plain")
        self.body = QtWidgets.QVBoxLayout(content)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(px(8))
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Maximum)

    def eventFilter(self, watched, event):
        result = super(FormArea, self).eventFilter(watched, event)
        if event.type() == QtCore.QEvent.LayoutRequest:     # 中身の大きさが変わった
            self.updateGeometry()
        return result

    def resizeEvent(self, event):
        super(FormArea, self).resizeEvent(event)
        if event.size().width() != event.oldSize().width():     # 文の折り返しが変わる
            self.updateGeometry()

    def sizeHint(self):
        size = self.widget().sizeHint()
        if self.body.hasHeightForWidth():
            size.setHeight(self.body.heightForWidth(self.viewport().width()))
        return size

    def minimumSizeHint(self):
        width = self.widget().minimumSizeHint().width()
        return QtCore.QSize(width + self.verticalScrollBar().sizeHint().width(), px(120))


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
