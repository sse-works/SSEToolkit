# -*- coding: utf-8 -*-
"""
Element Splitter

選択したSOPを、グループごと、またはアトリビュートの値ごとにBlastで分け、Mergeでまとめる。
"""
import hou
from hutil.Qt import QtWidgets

MAX_WITHOUT_ASKING = 50
_window = None


def group_patterns(node, use_points, attribute=None):
    """Blastの Group に入れる文字列の一覧。attribute を省略するとグループごと。"""
    geo = node.geometry()
    if attribute is None:
        groups = geo.pointGroups() if use_points else geo.primGroups()
        return [g.name() for g in groups]

    find = geo.findPointAttrib if use_points else geo.findPrimAttrib
    attrib = find(attribute)
    if attrib is None:
        raise ValueError("アトリビュート「{}」がありません。".format(attribute))
    if attrib.size() != 1 or attrib.isArrayType():
        raise ValueError("ベクトルや配列のアトリビュートでは分けられません。")
    elements = geo.points() if use_points else geo.prims()
    values = sorted({e.attribValue(attrib) for e in elements})
    quote = '@{}="{}"' if attrib.dataType() == hou.attribData.String else "@{}={}"
    return [quote.format(attribute, v) for v in values]


def split(node, patterns, use_points):
    """Blastを並べ、まとめたMergeを返す。"""
    parent = node.parent()
    merge = parent.createNode("merge")
    for i, pattern in enumerate(patterns):
        blast = parent.createNode("blast")
        blast.setInput(0, node)
        blast.parm("group").set(pattern)
        blast.parm("grouptype").set("points" if use_points else "prims")
        blast.parm("negate").set(True)
        blast.moveToGoodPosition()
        merge.setInput(i, blast)
    merge.moveToGoodPosition()
    merge.setDisplayFlag(True)
    return merge


class ElementSplitter(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(ElementSplitter, self).__init__(parent)
        self.setWindowTitle("Element Splitter")
        label = QtWidgets.QLabel("選択ノードを、Blastで要素ごとに分けます。")
        self.mode = QtWidgets.QComboBox()
        self.mode.addItems(["Group", "Attribute"])
        self.element = QtWidgets.QComboBox()
        self.element.addItems(["Point", "Primitive"])
        self.attribute = QtWidgets.QLineEdit()
        self.attribute.setPlaceholderText("Attribute name")
        self.attribute.setEnabled(False)
        self.mode.currentIndexChanged.connect(
            lambda index: self.attribute.setEnabled(index == 1))
        button = QtWidgets.QPushButton("Split")
        button.clicked.connect(self.run)

        form = QtWidgets.QFormLayout()
        form.addRow("Filter", self.mode)
        form.addRow("Class", self.element)
        form.addRow("Attribute", self.attribute)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(label)
        layout.addLayout(form)
        layout.addWidget(button)

    def run(self):
        nodes = [n for n in hou.selectedNodes() if isinstance(n, hou.SopNode)]
        if not nodes:
            hou.ui.displayMessage("SOPノードを選択してください", title=self.windowTitle())
            return
        use_points = self.element.currentText() == "Point"
        attribute = None
        if self.mode.currentText() == "Attribute":
            attribute = self.attribute.text().strip()
        try:
            patterns = group_patterns(nodes[0], use_points, attribute)
            if not patterns:
                raise ValueError("分ける対象がありません。")
            if len(patterns) > MAX_WITHOUT_ASKING and hou.ui.displayMessage(
                    "Blastを{}個作ります。続けますか？".format(len(patterns)),
                    buttons=("OK", "Cancel"), close_choice=1, title=self.windowTitle()):
                return
            with hou.undos.group("Element Splitter"):
                split(nodes[0], patterns, use_points)
        except (ValueError, hou.Error) as e:
            hou.ui.displayMessage(str(e), severity=hou.severityType.Error,
                                  title=self.windowTitle())


def show():
    global _window
    if _window is None:
        _window = ElementSplitter(hou.qt.mainWindow())
    _window.show()
    _window.raise_()
    _window.activateWindow()
    return _window
