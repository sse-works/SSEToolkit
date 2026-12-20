# -*- coding: utf-8 -*-
"""
Node Swapper

選択ノードと同じタイプのノードを、同じネットワークの中ですべて別のタイプに差し替える。
接続、位置、名前は引き継ぐ。パラメータの値は引き継がない。
"""
import hou
from hutil.Qt import QtWidgets

_dialog = None


def swap(node, new_type, color=None):
    """差し替えてできたノードを返す。"""
    parent = node.parent()
    old_type = node.type()
    if hou.nodeType(parent.childTypeCategory(), new_type) is None:
        raise ValueError("「{}」というノードタイプはありません。".format(new_type))

    created = []
    for old in [n for n in parent.children() if n.type() == old_type]:
        name = old.name()
        inputs = [(c.inputIndex(), c.inputItem(), c.inputItemOutputIndex())
                  for c in old.inputConnections()]
        outputs = [(c.outputItem(), c.inputIndex(), c.outputIndex())
                   for c in old.outputConnections()]
        new = parent.createNode(new_type)
        new.setPosition(old.position())
        for index, source, source_output in inputs:
            if index < new.type().maxNumInputs():
                new.setInput(index, source, source_output)
        for target, index, output in outputs:
            target.setInput(index, new, min(output, new.type().maxNumOutputs() - 1))
        if isinstance(old, hou.SopNode):
            if old.isDisplayFlagSet():
                new.setDisplayFlag(True)
            if old.isRenderFlagSet():
                new.setRenderFlag(True)
        old.destroy()
        new.setName(name, unique_name=True)
        new.setComment("Swapped from '{}'".format(old_type.name()))
        new.setGenericFlag(hou.nodeFlag.DisplayComment, True)
        if color is not None:
            new.setColor(color)
        created.append(new)
    for i, new in enumerate(created):
        new.setSelected(True, clear_all_selected=(i == 0))
    return created


class NodeSwapper(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(NodeSwapper, self).__init__(parent)
        self.setWindowTitle("Node Swapper")
        label = QtWidgets.QLabel(
            "選択ノードと同じタイプのノードを、同じネットワークの中で\n"
            "すべて、下のノードタイプに差し替えます。")
        self.node_type = QtWidgets.QLineEdit("null")
        self.use_color = QtWidgets.QCheckBox("色をつける")
        button = QtWidgets.QPushButton("Swap Nodes")
        button.clicked.connect(self.swap_nodes)

        layout = QtWidgets.QVBoxLayout(self)
        for widget in (label, self.node_type, self.use_color, button):
            layout.addWidget(widget)

    def swap_nodes(self):
        nodes = hou.selectedNodes()
        if not nodes:
            hou.ui.displayMessage("ノードを選択してください", title="Node Swapper")
            return
        color = hou.Color(1.0, 0.0, 0.0) if self.use_color.isChecked() else None
        try:
            with hou.undos.group("Swap Nodes"):
                swap(nodes[0], self.node_type.text().strip(), color)
        except (ValueError, hou.Error) as e:
            hou.ui.displayMessage(str(e), severity=hou.severityType.Error,
                                  title="Node Swapper")


def show():
    global _dialog
    if _dialog is None:
        _dialog = NodeSwapper(hou.qt.mainWindow())
    _dialog.show()
    _dialog.raise_()
    _dialog.activateWindow()
    return _dialog
