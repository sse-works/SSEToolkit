# -*- coding: utf-8 -*-
"""
Attribute's Origin (Picker)

SOPノードを選択して起動すると、そのノードのアトリビュート一覧を表示する。
一覧をクリックすると、そのアトリビュートを作ったノードへネットワークエディタが移動する。
作成元が複数ある場合は、同じ行をクリックするたびに次の候補へ移動する。

使い方:
    from ssetk import attr_origin
    attr_origin.show()
"""
import hou

from hutil.Qt import QtCore, QtGui, QtWidgets


CLASSES = (
    ("Point", "pointAttribs"),
    ("Vertex", "vertexAttribs"),
    ("Prim", "primAttribs"),
    ("Detail", "globalAttribs"),
)

_window = None


# ----------------------------------------------------------------------
# 探索
# ----------------------------------------------------------------------
def list_attributes(node, output=0):
    """ノードが持つアトリビュートを [(クラス, 名前, 型)] で返す。"""
    try:
        geo = node.geometry(output)
    except hou.Error:
        geo = None
    if geo is None:
        return []

    result = []
    for cls, method in CLASSES:
        for attr in sorted(getattr(geo, method)(), key=lambda a: a.name().lower()):
            size = attr.size()
            type_name = attr.dataType().name()
            if size > 1:
                type_name += "[{}]".format(size)
            result.append((cls, attr.name(), type_name))
    return result


def _object_merge_sources(node):
    """Object Mergeが参照しているSOPを返す。"""
    sources = []
    for i in range(1, node.evalParm("numobj") + 1):
        enabled = node.parm("enable{}".format(i))
        if enabled is not None and not enabled.eval():
            continue
        target = node.parm("objpath{}".format(i)).evalAsNode()
        if isinstance(target, hou.ObjNode):
            target = target.renderNode()
        if isinstance(target, hou.SopNode):
            sources.append((target, 0))
    return sources


def upstream(node):
    """実際に使われている上流を [(ノード, 出力番号)] で返す。"""
    type_name = node.type().nameComponents()[2]
    if type_name == "object_merge" and not node.isBypassed():
        return _object_merge_sources(node)

    connections = {}    # {入力番号: (ノード, 出力番号)}
    for c in node.inputConnections():
        input_index = c.inputIndex()
        source, output = c.inputNode(), c.inputItemOutputIndex()
        # サブネット内の入力端子なら、親の外側の接続までたどる
        while source is None or source == node.parent():
            indirect = c.subnetIndirectInput()
            if indirect is None:
                break
            outer = [p for p in indirect.parent().inputConnections()
                     if p.inputIndex() == indirect.number()]
            if not outer:
                break
            c = outer[0]
            source, output = c.inputNode(), c.inputItemOutputIndex()
        if isinstance(source, hou.SopNode):
            connections[input_index] = (source, output)

    # 使われていない枝を調べると、誤検出と無駄なクックの原因になる
    if node.isBypassed():
        return [connections[0]] if 0 in connections else []
    if type_name == "switch" and connections:
        index = min(max(node.evalParm("input"), 0), max(connections))
        return [connections[index]] if index in connections else []
    return [connections[i] for i in sorted(connections)]


def find_origins(node, cls, name):
    """アトリビュートを持つ上流をたどり、入力側に無くなる地点のノードを返す。"""
    origins = []
    visited = set()
    stack = [(node, 0)]
    while stack:
        current, output = stack.pop()
        key = (current.path(), output)
        if key in visited:
            continue
        visited.add(key)

        carriers = [
            (source, index) for source, index in upstream(current)
            if any(a[0] == cls and a[1] == name
                   for a in list_attributes(source, index))
        ]
        if carriers:
            stack.extend(reversed(carriers))
        elif current not in origins:
            origins.append(current)
    return origins


# ----------------------------------------------------------------------
# ネットワークエディタ
# ----------------------------------------------------------------------
def reveal(node, message, editor=None):
    """ノードを選択し、ネットワークエディタの中央に表示する。"""
    node.setCurrent(True, clear_all_selected=True)
    parent = node.parent()
    if editor is None:
        editors = [p for p in hou.ui.paneTabs()
                   if p.type() == hou.paneTabType.NetworkEditor and p.isCurrentTab()]
        if not editors:
            return
        editor = next((e for e in editors if e.pwd() == parent), editors[0])
    if editor.pwd() != parent:
        editor.setPwd(parent)
    editor.homeToSelection()
    editor.flashMessage(None, message, 2.0)


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
CLASS_COLORS = {
    "Point": "#4FA3E3",
    "Vertex": "#B583E0",
    "Prim": "#5DBB7A",
    "Detail": "#E39A4B",
}
ACCENT = "#F2A33A"
ROLE = QtCore.Qt.UserRole

STYLE = """
QWidget#attrOrigin { background: #2B2B2B; }
QWidget#attrOrigin QLabel { color: #9A9A9A; background: transparent; }
QWidget#attrOrigin QLabel#caption { color: #7E7E7E; font-weight: bold; }
QWidget#attrOrigin QPushButton#node {
    background: #363636; border: 1px solid #444444; border-radius: 6px;
    color: #EDEDED; font-weight: bold; text-align: left; padding: 8px 10px;
}
QWidget#attrOrigin QPushButton#node:hover { border-color: %(accent)s; }
QWidget#attrOrigin QPushButton#refresh {
    background: #363636; border: 1px solid #444444; border-radius: 6px;
    color: #D8D8D8; padding: 8px 12px;
}
QWidget#attrOrigin QPushButton#refresh:hover { background: #444444; }
QWidget#attrOrigin QPushButton#chip {
    background: #363636; border: 1px solid #363636; border-radius: 10px;
    color: #BDBDBD; padding: 3px 9px;
}
QWidget#attrOrigin QPushButton#chip:hover { border-color: #666666; }
QWidget#attrOrigin QPushButton#chip:checked { background: #5A5A5A; color: #FFFFFF; }
QWidget#attrOrigin QPushButton#chip:disabled { color: #5C5C5C; background: #2F2F2F; }
QWidget#attrOrigin QLineEdit {
    background: #1F1F1F; border: 1px solid #3C3C3C; border-radius: 6px;
    color: #EDEDED; padding: 6px 8px;
}
QWidget#attrOrigin QLineEdit:focus { border-color: %(accent)s; }
QWidget#attrOrigin QListWidget {
    background: #232323; border: 1px solid #3A3A3A; border-radius: 6px; outline: none;
}
""" % {"accent": ACCENT}


def _px(value):
    """画面の拡大率に合わせたピクセル数。"""
    try:
        return int(hou.ui.scaledSize(value))
    except Exception:
        return value


def _node_icon(node):
    try:
        return hou.qt.Icon(node.type().icon())
    except Exception:
        return QtGui.QIcon()


def _small_font(font):
    """少し小さい文字。Houdiniのフォントはピクセル指定なので両方に対応する。"""
    small = QtGui.QFont(font)
    if font.pixelSize() > 0:
        small.setPixelSize(max(int(font.pixelSize() * 0.88), 1))
    else:
        small.setPointSizeF(font.pointSizeF() * 0.88)
    return small


class _Delegate(QtWidgets.QStyledItemDelegate):
    """行の背景を描く共通部分。"""
    height = 30

    def sizeHint(self, option, index):
        return QtCore.QSize(0, _px(self.height))

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        rect = option.rect.adjusted(_px(3), _px(1), -_px(3), -_px(1))
        selected = bool(option.state & QtWidgets.QStyle.State_Selected)
        if selected or option.state & QtWidgets.QStyle.State_MouseOver:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor("#4A4033" if selected else "#303030"))
            painter.drawRoundedRect(rect, _px(4), _px(4))
        if selected:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(ACCENT))
            painter.drawRect(rect.left(), rect.top() + _px(4),
                             _px(3), rect.height() - _px(8))
        self.draw(painter, option, rect.adjusted(_px(10), 0, -_px(8), 0), index)
        painter.restore()

    @staticmethod
    def text(painter, font, color, rect, text, align, elide=QtCore.Qt.ElideRight):
        painter.setFont(font)
        painter.setPen(QtGui.QColor(color))
        text = QtGui.QFontMetrics(font).elidedText(text, elide, rect.width())
        painter.drawText(rect, int(align | QtCore.Qt.AlignVCenter), text)


class AttrDelegate(_Delegate):
    """[クラス]  名前 ........ 型"""

    def draw(self, painter, option, rect, index):
        cls, name, type_name = index.data(ROLE)
        small = _small_font(option.font)
        bold = QtGui.QFont(option.font)
        bold.setBold(True)
        metrics = QtGui.QFontMetrics(small)

        width = max(metrics.horizontalAdvance(c) for c in CLASS_COLORS) + _px(14)
        height = metrics.height() + _px(3)
        badge = QtCore.QRect(rect.left(), rect.center().y() - height // 2, width, height)
        color = QtGui.QColor(CLASS_COLORS[cls])
        fill = QtGui.QColor(color)
        fill.setAlpha(45)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(badge, height / 2.0, height / 2.0)
        self.text(painter, small, color, badge, cls, QtCore.Qt.AlignHCenter)

        type_width = metrics.horizontalAdvance(type_name) + _px(4)
        self.text(painter, small, "#8A8A8A",
                  QtCore.QRect(rect.right() - type_width, rect.top(), type_width, rect.height()),
                  type_name, QtCore.Qt.AlignRight)
        left = badge.right() + _px(10)
        self.text(painter, bold, "#EDEDED",
                  QtCore.QRect(left, rect.top(),
                               rect.right() - type_width - _px(8) - left, rect.height()),
                  name, QtCore.Qt.AlignLeft)


class OriginDelegate(_Delegate):
    """アイコン + ノード名 / 種類とパス"""
    height = 46

    def draw(self, painter, option, rect, index):
        name, detail = index.data(ROLE)
        size = _px(20)
        index.data(QtCore.Qt.DecorationRole).paint(
            painter, rect.left(), rect.center().y() - size // 2, size, size)
        bold = QtGui.QFont(option.font)
        bold.setBold(True)
        small = _small_font(option.font)
        left = rect.left() + size + _px(10)
        half = rect.height() // 2
        width = rect.right() - left
        self.text(painter, bold, "#FFFFFF",
                  QtCore.QRect(left, rect.top() + _px(3), width, half - _px(2)),
                  name, QtCore.Qt.AlignLeft)
        self.text(painter, small, "#9A9A9A",
                  QtCore.QRect(left, rect.top() + half, width, half - _px(3)),
                  detail, QtCore.Qt.AlignLeft, QtCore.Qt.ElideMiddle)


class ClickList(QtWidgets.QListWidget):
    """クリックと Enter の両方で picked を出すリスト。"""
    picked = QtCore.Signal(object)

    def __init__(self, delegate):
        super(ClickList, self).__init__()
        self._delegate = delegate       # 参照を保持しないと破棄される
        self.setItemDelegate(delegate)
        self.setMouseTracking(True)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.itemClicked.connect(lambda item: self.picked.emit(item))

    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) and self.currentItem():
            self.picked.emit(self.currentItem())
        else:
            super(ClickList, self).keyPressEvent(event)


class AttrOriginPicker(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(AttrOriginPicker, self).__init__(parent, QtCore.Qt.Tool)
        self.setObjectName("attrOrigin")
        self.setAttribute(QtCore.Qt.WA_StyledBackground)
        self.setWindowTitle("SSE  Attribute's Origin")
        self.setStyleSheet(STYLE)
        self.resize(_px(400), _px(560))
        self.node = None
        self.origins = []
        self._last = None      # 直前に選んだ (クラス, 名前)
        self._class = None     # 分類ボタンの状態。None は全部

        # 調べているノード
        self.node_button = QtWidgets.QPushButton()
        self.node_button.setObjectName("node")
        self.node_button.setIconSize(QtCore.QSize(_px(20), _px(20)))
        self.node_button.clicked.connect(self.back_to_node)
        refresh = QtWidgets.QPushButton("選択ノードで更新")
        refresh.setObjectName("refresh")
        refresh.clicked.connect(self.load_selection)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(_px(6))
        top.addWidget(self.node_button, 1)
        top.addWidget(refresh)

        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("アトリビュート名で絞り込み")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.apply_filter)

        # 分類ボタン
        self.chips = {}
        group = QtWidgets.QButtonGroup(self)
        chip_row = QtWidgets.QHBoxLayout()
        chip_row.setSpacing(_px(5))
        for cls in [None] + [c for c, _ in CLASSES]:
            chip = QtWidgets.QPushButton()
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.clicked.connect(lambda checked=False, c=cls: self.set_class(c))
            group.addButton(chip)
            chip_row.addWidget(chip)
            self.chips[cls] = chip
        chip_row.addStretch(1)

        self.attr_list = ClickList(AttrDelegate(self))
        self.attr_list.picked.connect(self.on_attr_picked)

        # 結果
        self.caption = QtWidgets.QLabel()
        self.caption.setObjectName("caption")
        self.message = QtWidgets.QLabel()
        self.message.setWordWrap(True)
        self.origin_list = ClickList(OriginDelegate(self))
        self.origin_list.picked.connect(
            lambda item: self.go_to(self.origin_list.row(item)))

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(_px(10), _px(10), _px(10), _px(10))
        layout.setSpacing(_px(8))
        layout.addLayout(top)
        layout.addWidget(self.filter)
        layout.addLayout(chip_row)
        layout.addWidget(self.attr_list, 1)
        layout.addWidget(self.caption)
        layout.addWidget(self.origin_list)
        layout.addWidget(self.message)
        self.load(None)

    # -- 読み込み ------------------------------------------------------
    def load_selection(self):
        nodes = [n for n in hou.selectedNodes() if isinstance(n, hou.SopNode)]
        self.load(nodes[-1] if nodes else None)

    def load(self, node):
        self.node = node
        self._class = None
        attributes = list_attributes(node) if node else []

        self.attr_list.clear()
        for attribute in attributes:
            item = QtWidgets.QListWidgetItem()
            item.setData(ROLE, attribute)
            item.setToolTip("{1}  ({0} {2})".format(*attribute))
            self.attr_list.addItem(item)

        for cls, chip in self.chips.items():
            count = sum(cls in (None, a[0]) for a in attributes)
            chip.setText("{} {}".format(cls or "All", count))
            chip.setEnabled(count > 0)
        self.chips[None].setChecked(True)

        self.node_button.setEnabled(node is not None)
        self.node_button.setIcon(_node_icon(node) if node else QtGui.QIcon())
        self.node_button.setText(node.name() if node else "ノード未選択")
        self.node_button.setToolTip(
            "{}\nクリックでこのノードへ戻る".format(node.path()) if node else "")

        if node is None:
            hint = "SOPノードを選択して「選択ノードで更新」を押してください。"
        elif attributes:
            hint = "アトリビュートをクリックすると、作成元のノードへ移動します。"
        else:
            hint = "アトリビュートがないか、ノードがエラーになっています。"
        self.clear_result(hint)
        self.apply_filter()

    def clear_result(self, hint):
        self._last = None
        self.origins = []
        self.origin_list.clear()
        self.origin_list.hide()
        self.caption.hide()
        self.message.setText(hint)
        self.message.show()

    # -- 絞り込み ------------------------------------------------------
    def set_class(self, cls):
        self._class = cls
        self.apply_filter()

    def apply_filter(self, *_):
        text = self.filter.text().lower()
        for i in range(self.attr_list.count()):
            item = self.attr_list.item(i)
            cls, name, _type = item.data(ROLE)
            item.setHidden(text not in name.lower() or self._class not in (None, cls))

    # -- 移動 ----------------------------------------------------------
    def pick(self, cls, name):
        """一覧から指定のアトリビュートを選んだのと同じ動作をする。"""
        self.filter.clear()
        self.chips[None].setChecked(True)
        self.set_class(None)
        for i in range(self.attr_list.count()):
            item = self.attr_list.item(i)
            if tuple(item.data(ROLE)[:2]) == (cls, name):
                self.attr_list.setCurrentItem(item)
                self.on_attr_picked(item)
                return

    def on_attr_picked(self, item):
        cls, name, _type = item.data(ROLE)
        try:
            origins = find_origins(self.node, cls, name)
        except hou.ObjectWasDeleted:
            self.load(None)
            return

        # 同じ行を続けて選んだら次の候補へ
        row = 0
        if self._last == (cls, name) and origins == self.origins:
            row = (self.origin_list.currentRow() + 1) % len(origins)
        self._last = (cls, name)
        self.origins = origins

        self.origin_list.clear()
        for origin in origins:
            entry = QtWidgets.QListWidgetItem()
            entry.setData(ROLE, (origin.name(), "{}   {}".format(
                origin.type().nameComponents()[2], origin.path())))
            entry.setIcon(_node_icon(origin))
            entry.setToolTip(origin.path())
            self.origin_list.addItem(entry)
        self.origin_list.setFixedHeight(
            _px(OriginDelegate.height) * min(len(origins), 3) + _px(4))
        self.origin_list.show()
        caption = "{} の作成元".format(name)
        if len(origins) > 1:
            caption += "   {}か所".format(len(origins))
        self.caption.setText(caption)
        self.caption.show()
        self.message.hide()
        self.go_to(row)

    def go_to(self, row):
        self.origin_list.setCurrentRow(row)
        try:
            origin = self.origins[row]
            reveal(origin, "{} : {}".format(self._last[1], origin.name()))
        except hou.ObjectWasDeleted:
            self.clear_result("ノードが削除されています。もう一度アトリビュートを選んでください。")

    def back_to_node(self):
        try:
            reveal(self.node, self.node.name())
        except hou.ObjectWasDeleted:
            self.load(None)


def show(node=None):
    """ウィンドウを開く。nodeを省略すると、現在の選択を使う。"""
    global _window
    if _window is None:
        _window = AttrOriginPicker(hou.qt.mainWindow())
    if node is None:
        _window.load_selection()
    else:
        _window.load(node)
    _window.show()
    _window.raise_()
    _window.activateWindow()
    return _window


# ----------------------------------------------------------------------
# 右クリックメニュー (OPmenu.xml から呼ばれる)
# ----------------------------------------------------------------------
def menu_items(node):
    """[トークン, ラベル, ...] を返す。右クリックだけで重いクックが走るのを防ぐため、
    未クックのノードでは空を返す（ウィンドウからは調べられる）。"""
    if node.needsToCook():
        return []
    items = []
    for cls, name, type_name in list_attributes(node):
        items += ["{}:{}".format(cls, name),
                  "{}  ({} {})".format(name, cls, type_name)]
    return items


def menu_jump(token, node, editor=None):
    """作成元へ移動する。複数あるときは、選べるようウィンドウも開く。"""
    cls, name = token.split(":", 1)
    origins = find_origins(node, cls, name)
    if len(origins) == 1:
        reveal(origins[0], "{} : {}".format(name, origins[0].name()), editor)
    else:
        show(node).pick(cls, name)
