# -*- coding: utf-8 -*-
"""Sticky Noteを作るツールの共通部分。"""
import hou


def bounds(nodes):
    """ノード全体を囲む範囲。"""
    rect = hou.BoundingRect()
    for node in nodes:
        corner = node.position()
        rect.enlargeToContain(corner)
        rect.enlargeToContain(corner + node.size())
    return rect


def create(nodes, text, text_size, size, side="top", gap=0.4):
    """ノードの上 (top) か左 (left) に、重ならないようSticky Noteを作る。"""
    rect = bounds(nodes)
    note = nodes[0].parent().createStickyNote()
    note.setText(text)
    note.setTextSize(text_size)
    note.setSize(size)
    if side == "left":
        corner = (rect.min().x() - gap - size[0], rect.max().y() - size[1])
    else:
        corner = (rect.min().x(), rect.max().y() + gap)
    note.setPosition(hou.Vector2(corner))
    return note
