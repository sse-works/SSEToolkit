# -*- coding: utf-8 -*-
"""
Parms on Sticky

選択ノードの、初期値から変えたパラメータをSticky Noteに書き出す。
"""
import datetime

import hou

from ssetk import notes

TEXT_SIZE = 0.25
LINE_HEIGHT = 0.36      # 文字サイズ0.25のときの1行の高さ
CHAR_WIDTH = 0.15


def changed_values(node):
    """初期値から変えたパラメータを {名前: 値} で返す。"""
    values = {}
    for parm in node.parms():
        if parm.isAtDefault():
            continue
        try:
            values[parm.name()] = parm.evalAsString()
        except hou.Error:
            values[parm.name()] = parm.rawValue()
    return values


def changed_parms(node):
    """["名前: 値", ...] を返す。"""
    return ["{}: {}".format(name, value) for name, value in changed_values(node).items()]


def build_text(nodes):
    blocks = [datetime.datetime.now().strftime("%Y/%m/%d %H:%M:%S")]
    for node in nodes:
        body = changed_parms(node) or ["(変更なし)"]
        blocks.append("\n".join(["[{}]".format(node.name())] + body))
    return "\n\n".join(blocks)


def run():
    nodes = hou.selectedNodes()
    if not nodes:
        hou.ui.displayMessage("ノードを選択してください", title="Parms on Sticky")
        return None

    text = build_text(nodes)
    lines = text.split("\n")
    size = (min(max(max(len(line) for line in lines) * CHAR_WIDTH + 0.4, 3.7), 14.0),
            max(len(lines) * LINE_HEIGHT + 0.4, 2.0))
    with hou.undos.group("Parms on Sticky"):
        note = notes.create(nodes, text, TEXT_SIZE, size, side="left")
        note.setColor(hou.Color(0, 0, 0))
        note.setTextColor(hou.Color(0.84, 0.84, 0.84))
    return note
