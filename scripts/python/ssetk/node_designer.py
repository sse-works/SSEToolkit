# -*- coding: utf-8 -*-
"""
Node Designer

ネットワークの中のノードの、色と形をまとめて変える。
"""
import glob
import json
import os
from functools import partial

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common
from ssetk.sticky_note_pad import ColorButton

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


def shape_icon(outline):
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
        painter.setBrush(QtGui.QColor(204, 204, 204))
        painter.drawPolygon(polygon)
        painter.end()
    return QtGui.QIcon(pixmap)


class ShapePicker(QtWidgets.QDialog):
    def __init__(self, outlines, parent=None):
        super(ShapePicker, self).__init__(parent)
        self.setWindowTitle("Select Node Shape")
        self.shape = None
        layout = QtWidgets.QGridLayout(self)
        for i, name in enumerate(sorted(outlines)):
            button = QtWidgets.QPushButton(shape_icon(outlines[name]), name)
            button.setIconSize(QtCore.QSize(ICON, ICON))
            button.clicked.connect(partial(self._choose, name))
            layout.addWidget(button, i // 6, i % 6)

    def _choose(self, name, *_):
        self.shape = name
        self.accept()


class NodeDesigner(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(NodeDesigner, self).__init__(parent)
        self.setWindowTitle(TITLE)
        self.outlines = shapes()
        self.shape = "rect"

        self.scope = QtWidgets.QComboBox()
        self.scope.addItems(["選択ノードと同じタイプのノード", "ネットワークの中のすべてのノード"])
        self.color_button = ColorButton(QtGui.QColor(204, 204, 204))
        self.shape_button = QtWidgets.QPushButton()
        self.shape_button.setFixedWidth(70)
        self.shape_button.setIconSize(QtCore.QSize(ICON, ICON))
        self.shape_button.setIcon(shape_icon(self.outlines.get(self.shape)))
        self.shape_button.clicked.connect(self.choose_shape)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel("今のネットワークのノードの、色か形をまとめて変えます。"))
        layout.addWidget(self.scope)
        for title, button, apply, reset in (
                ("色", self.color_button, self.apply_color, self.reset_color),
                ("形", self.shape_button, self.apply_shape, self.reset_shape)):
            box = QtWidgets.QGroupBox(title)
            row = QtWidgets.QHBoxLayout(box)
            row.addWidget(button)
            for label, function in (("適用", apply), ("リセット", reset)):
                push = QtWidgets.QPushButton(label)
                push.clicked.connect(function)
                row.addWidget(push)
            layout.addWidget(box)

    def choose_shape(self):
        picker = ShapePicker(self.outlines, self)
        if picker.exec_() and picker.shape:
            self.shape = picker.shape
            self.shape_button.setIcon(shape_icon(self.outlines[self.shape]))

    def targets(self):
        if self.scope.currentIndex() == 1:
            editor = common.network_editor()
            return editor.pwd().children() if editor else ()
        nodes = common.selected(TITLE)
        if not nodes:
            return ()
        return [n for n in nodes[0].parent().children() if n.type() == nodes[0].type()]

    def _apply(self, label, function):
        with hou.undos.group(label):
            for node in self.targets():
                function(node)

    def apply_color(self):
        color = self.color_button.hou_color()
        self._apply("Node Color Change", lambda n: n.setColor(color))

    def reset_color(self):
        self._apply("Node Color Reset", reset_color)

    def apply_shape(self):
        self._apply("Node Shape Change", lambda n: set_shape(n, self.shape))

    def reset_shape(self):
        self._apply("Node Shape Reset", lambda n: set_shape(n, ""))


def show():
    return common.show_window(NodeDesigner)
