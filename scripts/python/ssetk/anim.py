# -*- coding: utf-8 -*-
"""再生バーとキーのツール。"""
import hou
from hutil.Qt import QtWidgets

from ssetk import common


class TravelPlaybar(QtWidgets.QDialog):
    """よく見るフレームを3つ入れておき、ボタンで移動する。"""

    def __init__(self, parent=None):
        super(TravelPlaybar, self).__init__(parent)
        self.setWindowTitle("Travel Playbar")
        start, end = hou.playbar.playbackRange()
        layout = QtWidgets.QHBoxLayout(self)
        self.frames = []
        for value in (start, hou.frame(), end):
            spin = QtWidgets.QSpinBox()
            spin.setRange(-1000000, 1000000)
            spin.setValue(int(value))
            button = QtWidgets.QPushButton("go")
            button.clicked.connect(lambda *_, s=spin: hou.setFrame(s.value()))
            column = QtWidgets.QVBoxLayout()
            column.addWidget(spin)
            column.addWidget(button)
            layout.addLayout(column)
            self.frames.append(spin)


def travel_playbar():
    return common.show_window(TravelPlaybar)


def scope_all():
    """選択ノードの、キーを打ったチャンネルをすべてアニメーションエディタに出す。"""
    for node in common.selected("Scope All on AniEditor"):
        for parm in node.parms():
            if parm.keyframes():
                parm.setScope(True)


def move_keys(nodes, start):
    """いちばん早いキーが start に来るよう、すべてのキーを同じだけずらす。ずらした量を返す。

    キーが1つだけのものは、エクスプレッションのことが多いので動かさない。
    """
    parms = [p for n in nodes for p in n.parms() if len(p.keyframes()) > 1 and not p.isLocked()]
    if not parms:
        return None
    offset = start - min(k.frame() for p in parms for k in p.keyframes())
    if offset:
        for parm in parms:
            keys = parm.keyframes()
            parm.deleteAllKeyframes()
            for key in keys:
                key.setFrame(key.frame() + offset)
                parm.setKeyframe(key)
    return offset


def move_keys_to_start():
    title = "Move Keys to $FSTART"
    selected = common.selected(title)
    if not selected:
        return
    nodes = dict.fromkeys(selected)
    for node in selected:
        nodes.update(dict.fromkeys(node.allSubChildren()))
    with hou.undos.group(title):
        if move_keys(nodes, hou.playbar.playbackRange()[0]) is None:
            common.message("2つ以上のキーを打ったパラメータがありません。", title)
