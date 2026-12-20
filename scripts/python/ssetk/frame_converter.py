# -*- coding: utf-8 -*-
"""
$F Converter

ファイルパスなどの $F を、オフセット、ループ、範囲の制限を付けた式に置き換える。
"""
import re

import hou
from hutil.Qt import QtCore, QtWidgets

from ssetk import common

TITLE = "$F Converter"
# $F と $F4 だけ。$FF、$FPS、$FSTART などは対象にしない
FRAME = re.compile(r"\$F(\d*)(?![A-Za-z0-9_])")


def build_expression(clamp=None, offset=None, loop=None, from_zero=False):
    """範囲の制限 → オフセット → ループ の順にかける。"""
    expr = "$F"
    if clamp is not None:
        expr = "clamp({}, {}, {})".format(expr, clamp[0], clamp[1])
    if offset:
        expr = "{}{:+d}".format(expr, -offset)
    if loop is not None:
        expr = "({})%{}".format(expr, loop) if from_zero else "(({})-1)%{}+1".format(expr, loop)
    return expr


def convert(text, expr):
    def outside(match):
        digits = int(match.group(1) or 0)
        return "`padzero({}, {})`".format(digits, expr) if digits > 1 else "`{}`".format(expr)

    # `...` の中はすでに式なので、かっこで包むだけにする
    parts = text.split("`")
    for i, part in enumerate(parts):
        parts[i] = FRAME.sub(outside if i % 2 == 0 else (lambda m: "({})".format(expr)), part)
    return "`".join(parts)


def frame_parms(node):
    found = []
    for parm in node.parms():
        if parm.parmTemplate().type() != hou.parmTemplateType.String or parm.keyframes():
            continue
        try:
            if FRAME.search(parm.unexpandedString()):
                found.append(parm)
        except hou.Error:
            continue
    return found


class FrameConverter(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(FrameConverter, self).__init__(parent)
        self.setWindowTitle(TITLE)
        self.resize(480, 480)

        self.parms = QtWidgets.QListWidget()
        refresh = QtWidgets.QPushButton("選択ノードから読み直す")
        refresh.clicked.connect(self.refresh)

        self.use_offset, self.offset = QtWidgets.QCheckBox("オフセット"), self._spin(1000)
        self.use_loop, self.loop = QtWidgets.QCheckBox("ループ"), self._spin(60, 1)
        self.use_clamp = QtWidgets.QCheckBox("範囲の制限")
        self.clamp_in, self.clamp_out = self._spin(1001), self._spin(1200)
        self.from_zero = QtWidgets.QCheckBox("ファイルの番号は0から始まる")

        grid = QtWidgets.QGridLayout()
        for row, widgets in enumerate(((self.use_offset, self.offset),
                                       (self.use_loop, self.loop, self.from_zero),
                                       (self.use_clamp, self.clamp_in, self.clamp_out))):
            for column, widget in enumerate(widgets):
                grid.addWidget(widget, row, column)
            for widget in widgets[1:]:
                widget.setEnabled(False)
                widgets[0].toggled.connect(widget.setEnabled)

        apply = QtWidgets.QPushButton("適用")
        apply.clicked.connect(self.apply)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel("チェックしたパラメータの $F を、式に置き換えます。"))
        layout.addWidget(self.parms)
        layout.addWidget(refresh)
        layout.addLayout(grid)
        layout.addWidget(apply)
        self.refresh()

    @staticmethod
    def _spin(value, low=-1000000):
        spin = QtWidgets.QSpinBox()
        spin.setRange(low, 1000000)
        spin.setValue(value)
        return spin

    def refresh(self):
        self.parms.clear()
        for node in hou.selectedNodes():
            for parm in frame_parms(node):
                item = QtWidgets.QListWidgetItem("{}/{}    {}".format(
                    node.name(), parm.name(), parm.unexpandedString()))
                item.setData(QtCore.Qt.UserRole, parm.path())
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.Checked)
                self.parms.addItem(item)

    def expression(self):
        return build_expression(
            (self.clamp_in.value(), self.clamp_out.value()) if self.use_clamp.isChecked() else None,
            self.offset.value() if self.use_offset.isChecked() else None,
            self.loop.value() if self.use_loop.isChecked() else None,
            self.from_zero.isChecked())

    def apply(self):
        items = [self.parms.item(i) for i in range(self.parms.count())]
        parms = [hou.parm(i.data(QtCore.Qt.UserRole)) for i in items
                 if i.checkState() == QtCore.Qt.Checked]
        expr = self.expression()
        if not parms:
            common.message("$F の入ったパラメータがありません。\n"
                           "ノードを選択して「選択ノードから読み直す」を押してください。", TITLE)
        elif expr == "$F":
            common.message("オフセット、ループ、範囲の制限のどれかを選んでください。", TITLE)
        elif self.use_clamp.isChecked() and self.clamp_in.value() > self.clamp_out.value():
            common.message("範囲の開始が、終了より後になっています。", TITLE)
        else:
            with hou.undos.group(TITLE):
                for parm in parms:
                    if parm is None:
                        continue
                    try:
                        parm.set(convert(parm.unexpandedString(), expr))
                    except hou.Error as e:
                        common.message("{}\n{}".format(parm.path(), e.instanceMessage()), TITLE, True)
            self.refresh()


def show():
    return common.show_window(FrameConverter)
