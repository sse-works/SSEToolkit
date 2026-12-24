# -*- coding: utf-8 -*-
"""
Node Designer

ネットワークの中のノードの、色と形をまとめて変える。
"""
import glob
import json
import os

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, style

TITLE = "Node Designer"
ICON = 30

# リセットしたときの色。ここにないタイプは DEFAULT_COLOR
DEFAULT_COLOR = (0.8, 0.8, 0.8)
COLORS = [
    ((0.6, 0.7, 0.77), "null"),
    ((0.7, 0.9, 0.6), "dopnet solver pyrosolver flipsolver vellumsolver rbdbulletsolver "
                      "kinefx::ragdollsolver skinsolvervellum musclesolvervellum "
                      "tissuesolvervellum shallowwatersolver"),
    ((0.9, 0.8, 0.55), "file filecache filemerge heightfield_file alembic kinefx::fbxskinimport "
                       "kinefx::fbxanimimport kinefx::fbxcharacterimport"),
    ((1.0, 0.65, 0.1), "copytopoints copy copyxform"),
    ((0.75, 0.4, 0.0), "block_begin block_end"),
    ((0.8, 1.0, 0.7), "switch sse_switchwithradiobuttons sse_switchtrio"),
    ((0.75, 0.75, 0.0), "compile_begin compile_end"),
    ((0.55, 0.3, 0.4), "ropnet"),
    ((0.65, 0.4, 0.5), "rop_alembic rop_fbx kinefx::rop_fbxanimoutput "
                       "kinefx::rop_fbxcharacteroutput"),
    ((0.3, 0.5, 0.65), "matnet shopnet"),
    ((0.67, 0.4, 0.25), "chopnet"),
    ((0.3, 0.3, 0.3), "vopnet"),
    ((0.5, 0.5, 0.35), "cop2net"),
    ((0.52, 0.8, 0.9), "testgeometry_squab testgeometry_pighead testgeometry_rubbertoy "
                       "testgeometry_shaderball"),
    ((0.9, 0.6, 0.35), "redshift_packedProxySOP Redshift_Proxy_Output Redshift_ROP Redshift_AOVs"),
    ((0.3, 0.55, 0.75), "cam sse_SceneScaledCamera sse_cam_xctrl"),
    ((0.77, 0.56, 0.65), "sse_AET_collector sse_AET_exporter sse_AET_keeper sse_AET_namer"),
]
_COLOR_OF = {name: color for color, names in COLORS for name in names.split()}


def reset_color(node):
    _, namespace, name, _ = node.type().nameComponents()
    key = "{}::{}".format(namespace, name) if namespace else name
    node.setColor(hou.Color(_COLOR_OF.get(key, DEFAULT_COLOR)))


def set_shape(node, shape):
    node.setUserData("nodeshape", shape)


def ignores_shape(node):
    """形を設定しても、見た目が変わらないノードか。

    TOPのタスクを表示するノードは、Houdiniが専用の形で描く。TOPのノードのほか、
    File Cacheのように targettopnetwork でTOPを指すノードも同じ（20.5で確認）。
    """
    node_type = node.type()
    if node_type.category() == hou.topNodeTypeCategory():
        return node_type.maxNumOutputs() > 0        # スケジューラの形は変わる
    if node_type.childTypeCategory() == hou.topNodeTypeCategory():
        return node_type.maxNumOutputs() > 0        # /objや/outのTOP Networkの形は変わる
    parm = node.parm("targettopnetwork")
    try:
        target = parm.evalAsNode() if parm else None
    except (hou.Error, TypeError):
        return False
    return target is not None and hou.topNodeTypeCategory() in (
        target.type().category(), target.type().childTypeCategory())


def reset_selected_colors():
    with hou.undos.group("Reset Node Color"):
        for node in common.selected("Reset Node Color"):
            reset_color(node)


def reset_selected_shapes():
    with hou.undos.group("Reset Node Shape"):
        for node in common.selected("Reset Node Shape"):
            set_shape(node, "")


def pick_color():
    """カラーピッカーを開き、選択ノードの色を変える。"""
    nodes = common.selected("Pick Node Color")
    if not nodes:
        return

    def changed(color, _alpha):
        if color is not None:
            for node in nodes:
                node.setColor(color)

    hou.ui.openColorEditor(changed, include_alpha=False, initial_color=nodes[0].color())


def shapes():
    """{形の名前: 輪郭の点}。Houdiniの config/NodeShapes から読む。"""
    found = {}
    try:
        folders = hou.findDirectories("config/NodeShapes")
    except hou.OperationFailed:
        return found
    for folder in folders:
        for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                found.setdefault(data["name"], data["outline"])
            except (OSError, ValueError, KeyError):
                continue
    return found


def shape_icon(outline, color=None):
    pixmap = QtGui.QPixmap(ICON, ICON)
    pixmap.fill(QtCore.Qt.transparent)
    if outline:
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        scale = (ICON - 4) / max(max(xs) - min(xs), max(ys) - min(ys), 1e-6)
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        polygon = QtGui.QPolygonF([
            QtCore.QPointF(ICON / 2 + (x - cx) * scale, ICON / 2 - (y - cy) * scale)
            for x, y in outline])
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(color or QtGui.QColor(204, 204, 204))
        painter.drawPolygon(polygon)
        painter.end()
    return style.plain_icon(pixmap)


SELECTED, SAME_TYPE, ALL = range(3)
SCOPES = ("選択ノード", "同じタイプ", "すべて")
COLUMNS = 9


class NodeDesigner(style.Window):
    """色か形をクリックすると、その場でノードに反映する。"""

    def __init__(self, parent=None):
        super(NodeDesigner, self).__init__(TITLE, 430, 560, parent)
        self.outlines = shapes()
        self.scope = SELECTED

        self.chips = []
        group = QtWidgets.QButtonGroup(self)
        for i, text in enumerate(SCOPES):
            chip = style.button(text, lambda i=i: self.set_scope(i), "chip")
            chip.setCheckable(True)
            group.addButton(chip)
            self.chips.append(chip)
        self.chips[SELECTED].setChecked(True)
        self.status = style.label()
        self.body.addLayout(style.row(*self.chips))
        self.body.addWidget(self.status)
        self.shape_note = style.label()
        self.shape_note.setWordWrap(True)
        self.shape_note.hide()
        self.body.addWidget(self.shape_note)

        self.body.addWidget(style.label("色", "caption"))
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(style.px(5))
        self.swatches = []
        for i, rgb in enumerate([DEFAULT_COLOR] + [c for c, _ in COLORS]):
            color = QtGui.QColor.fromRgbF(*rgb)
            swatch = QtWidgets.QPushButton()
            swatch.setAutoDefault(False)
            swatch.setFixedHeight(style.px(26))
            swatch.setToolTip(color.name())
            swatch.setStyleSheet(
                "QPushButton { background: %s; border: 2px solid #2B2B2B; border-radius: 5px; }"
                "QPushButton:hover { border-color: #FFFFFF; }" % color.name())
            swatch.clicked.connect(lambda *_, c=color: self.apply_color(c))
            grid.addWidget(swatch, i // COLUMNS, i % COLUMNS)
            self.swatches.append(swatch)
        self.body.addLayout(grid)
        self.body.addLayout(style.row(
            style.button("ほかの色…", self.choose_color),
            style.button("標準の色に戻す", self.reset_color)))

        self.body.addWidget(style.label("形", "caption"))
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("形の名前で絞り込み")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.apply_filter)
        self.body.addWidget(self.filter)
        self.shape_list = QtWidgets.QListWidget()
        self.shape_list.setViewMode(QtWidgets.QListView.IconMode)
        self.shape_list.setResizeMode(QtWidgets.QListView.Adjust)
        self.shape_list.setMovement(QtWidgets.QListView.Static)
        self.shape_list.setIconSize(QtCore.QSize(style.px(ICON), style.px(ICON)))
        self.shape_list.setGridSize(QtCore.QSize(style.px(76), style.px(60)))
        self.shape_list.setTextElideMode(QtCore.Qt.ElideRight)
        for name in sorted(self.outlines):
            item = QtWidgets.QListWidgetItem(shape_icon(self.outlines[name]), name)
            item.setToolTip(name)
            self.shape_list.addItem(item)
        self.shape_list.itemClicked.connect(lambda item: self.apply_shape(item.text()))
        self.body.addWidget(self.shape_list, 1)
        self.body.addLayout(style.row(style.button("標準の形に戻す", self.reset_shape)))
        self.refresh_status()

    # -- 対象 ----------------------------------------------------------
    def targets(self):
        if self.scope == ALL:
            editor = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
            return list(editor.pwd().children()) if editor else []
        nodes = list(hou.selectedNodes())
        if self.scope == SELECTED or not nodes:
            return nodes
        types = {n.type() for n in nodes}
        return [n for n in nodes[0].parent().children() if n.type() in types]

    def set_scope(self, scope):
        self.scope = scope
        self.refresh_status()

    def refresh_status(self):
        nodes = self.targets()
        self.status.setText("{}個のノードが対象です。クリックするとすぐに変わります。".format(len(nodes))
                            if nodes else "ネットワークエディタでノードを選択してください。")
        self.refresh_shape_note(nodes)

    def refresh_shape_note(self, nodes):
        fixed = sum(ignores_shape(n) for n in nodes)
        if fixed:
            self.shape_note.setText(
                "{}{}個は、Houdiniの仕様で形が変わりません（File Cacheなど、TOPを使うノード）。"
                "色は変わります。".format("うち" if fixed < len(nodes) else "この", fixed))
        self.shape_note.setVisible(bool(fixed))

    def enterEvent(self, event):
        """ネットワークエディタで選び直して戻ってきたら、個数を更新する。"""
        self.refresh_status()
        super(NodeDesigner, self).enterEvent(event)

    def apply_filter(self, text):
        for i in range(self.shape_list.count()):
            item = self.shape_list.item(i)
            item.setHidden(text.strip().lower() not in item.text().lower())

    # -- 変更 ----------------------------------------------------------
    def _apply(self, label, function, unseen=None):
        """unseen(node) が真のノードは、設定はするが「変更した」数に入れない。"""
        nodes = self.targets()
        if not nodes:
            self.refresh_status()
            return
        changed = failed = 0
        with hou.undos.group(label):
            for node in nodes:
                try:
                    function(node)
                except hou.Error:       # ロックされたHDAの中など
                    failed += 1
                else:
                    changed += not (unseen and unseen(node))
        text = "{}個のノードを変更しました。".format(changed)
        if failed:
            text += " {}個は変更できませんでした。".format(failed)
        self.status.setText(text)
        self.refresh_shape_note(nodes)

    def apply_color(self, color):
        value = hou.Color(color.redF(), color.greenF(), color.blueF())
        self._apply("Node Color Change", lambda n: n.setColor(value))

    def choose_color(self):
        nodes = self.targets()
        start = QtGui.QColor.fromRgbF(*(nodes[0].color().rgb() if nodes else DEFAULT_COLOR))
        color = QtWidgets.QColorDialog.getColor(start, self)
        if color.isValid():
            self.apply_color(color)

    def reset_color(self):
        self._apply("Node Color Reset", reset_color)

    def apply_shape(self, shape):
        self._apply("Node Shape Change", lambda n: set_shape(n, shape), ignores_shape)

    def reset_shape(self):
        self._apply("Node Shape Reset", lambda n: set_shape(n, ""))


def show():
    return common.show_window(NodeDesigner)
