# -*- coding: utf-8 -*-
"""
$F Converter

ファイルパスなどの $F を、オフセット、ループ、クランプを付けた式に置き換える。
ディスクにある連番を調べ、最初の番号と枚数を初期値として提案する（手で変えられる）。
"""
import math
import os
import re

import hou
from hutil.Qt import QtCore, QtWidgets

from ssetk import common, style

TITLE = "$F Converter"
# $F と $F4 だけ。$FF、$FPS、$FSTART などは対象にしない
FRAME = re.compile(r"\$F(\d*)(?![A-Za-z0-9_])")
PROBE = 8765432         # 連番の番号がパスのどこに入るかを調べるための、目印のフレーム
MAX_CHECK = 20000       # 再生範囲がこれより長いときは、間引いて確認する
CLAMP_MODES = ("再生範囲", "連番の長さ", "手入力")
PLAYBACK, SEQUENCE, MANUAL = range(3)


# ----------------------------------------------------------------------
# 変換
# ----------------------------------------------------------------------
def build_expression(clamp=None, offset=None, loop=None, first=1):
    """クランプ → オフセット → ループ の順にかける。first はループの最初の番号。"""
    expr = "$F"
    if clamp is not None:
        expr = "clamp({}, {}, {})".format(expr, clamp[0], clamp[1])
    if offset:
        expr = "{}{:+d}".format(expr, -offset)
    if loop is not None:
        expr = ("(({0})-{2})%{1}+{2}" if first else "({0})%{1}").format(expr, loop, first)
    return expr


def map_frame(frame, clamp=None, offset=None, loop=None, first=1):
    """build_expression の式と同じ計算をする。"""
    if clamp is not None:
        frame = min(max(frame, clamp[0]), clamp[1])
    frame -= offset or 0
    if loop is not None:
        # Houdiniの % は、Pythonの % と違って負の数の符号を残す
        frame = int(math.fmod(frame - first, loop)) + first
    return frame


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


# ----------------------------------------------------------------------
# 連番の検出
# ----------------------------------------------------------------------
def find_numbers(parm):
    """ディスクにある連番の番号を、小さい順に返す。分からなければ空。

    $F がフォルダ名にもある、すでに式に変換済み、などの迷うものは判別しない。
    """
    matches = FRAME.findall(parm.unexpandedString())
    if len(matches) != 1:
        return []
    try:
        folder, name = os.path.split(parm.evalAtFrame(PROBE))
    except hou.Error:
        return []
    mark = str(PROBE)
    if mark in folder or name.count(mark) != 1:
        return []
    before, after = name.split(mark)
    pattern = re.compile(re.escape(before) + r"(\d+)" + re.escape(after) + r"\Z",
                         re.IGNORECASE if os.name == "nt" else 0)
    padding = int(matches[0] or 0)
    numbers = set()
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                match = pattern.match(entry.name)
                # $F4 なら 0010 だけ、$F なら 10 だけが、実際に読まれる名前
                if match and match.group(1) == str(int(match.group(1))).zfill(padding):
                    numbers.add(int(match.group(1)))
    except OSError:
        return []
    return sorted(numbers)


def length(numbers):
    return numbers[-1] - numbers[0] + 1


def describe(numbers):
    if not numbers:
        return "未検出"
    missing = length(numbers) - len(numbers)
    return "{}〜{}（{}枚、{}）".format(
        numbers[0], numbers[-1], len(numbers),
        "{}枚の抜けあり".format(missing) if missing else "抜けなし")


def playback_range():
    return tuple(int(v) for v in hou.playbar.playbackRange())


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
class Card(QtWidgets.QFrame):
    """パラメータ1つ分。変換前、変換後、今のフレームで読むファイル、連番を並べる。"""

    def __init__(self, parm):
        super(Card, self).__init__()
        self.setObjectName("card")
        self.path = parm.path()
        self.numbers = find_numbers(parm)
        self._known = set(self.numbers)
        self.check = QtWidgets.QCheckBox("{} / {}".format(
            parm.node().name(), parm.description() or parm.name()))
        self.check.setChecked(True)
        self.check.setToolTip(self.path)
        self.before = style.ElidedLabel(parm.unexpandedString())
        self.after = style.ElidedLabel("", "accent")
        self.file = style.ElidedLabel()
        self.warning = style.ElidedLabel("", "warning")
        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(style.px(8), style.px(6), style.px(8), style.px(6))
        layout.setVerticalSpacing(style.px(3))
        layout.addWidget(self.check, 0, 0, 1, 2)
        for row, (title, widget) in enumerate((
                ("変換前", self.before), ("変換後", self.after), ("ファイル", self.file),
                ("連番", style.ElidedLabel(describe(self.numbers)))), 1):
            layout.addWidget(style.label(title, "caption"), row, 0)
            layout.addWidget(widget, row, 1)
        layout.addWidget(self.warning, 5, 0, 1, 2)
        layout.setColumnStretch(1, 1)

    def update_preview(self, settings, frame, mapping):
        """mapping は再生範囲の [(シーンのフレーム, ファイルの番号)]。"""
        parm = hou.parm(self.path)
        if parm is None:
            self.file.set_full_text("ノードが削除されています")
            self.warning.hide()
            return
        text, expr = parm.unexpandedString(), build_expression(**settings)
        self.before.set_full_text(text)
        self.after.set_full_text(text if expr == "$F" else convert(text, expr))
        try:
            path = parm.evalAtFrame(map_frame(frame, **settings))
            self.file.set_full_text("{}   {}".format(
                "●あり" if os.path.isfile(path) else "○まだない", os.path.basename(path)))
            self.file.setToolTip(path)
        except hou.Error:
            self.file.set_full_text("計算できません")

        outside = [pair for pair in mapping if pair[1] not in self._known] if self._known else []
        self.warning.setVisible(bool(outside))
        if outside:
            self.warning.set_full_text(
                "再生範囲の中に、ファイルのないフレームがあります（例: {} → {}）".format(*outside[0]))


class FrameConverter(style.Window):
    def __init__(self, parent=None):
        super(FrameConverter, self).__init__(TITLE, 580, 620, parent)
        self.cards = []

        start, end = playback_range()
        self.use_shift = self._box("オフセット", "IMAGE_diff_frame_offset",
                                   "シーンでの開始フレームで、ファイルの最初の番号を読むようにずらす")
        self.start = self._spin(start)
        self.first = self._spin(1)
        self.use_loop = self._box("ループ", "CHOP_cycle",
                                  "ファイルの最初の番号から、指定した枚数を繰り返す")
        self.loop = self._spin(60, 1)
        self.use_clamp = self._box("クランプ", "VOP_clamp",
                                   "範囲より前は開始フレーム、後は終了フレームの絵で止める")
        self.clamp_in, self.clamp_out = self._spin(start), self._spin(end)
        self.zero = style.button("0", lambda: self.first.setValue(0), "chip")
        self.one = style.button("1", lambda: self.first.setValue(1), "chip")
        self.detected = style.label("", "accent")
        self.restore_button = style.button("検出値に戻す", self.propose)
        self.clamp_mode = QtWidgets.QComboBox()
        self.clamp_mode.addItems(CLAMP_MODES)
        self.clamp_mode.setToolTip(
            "シーンのどのフレームで止めるか\n"
            "再生範囲: 今の再生範囲に合わせる\n"
            "連番の長さ: 検出した連番の、最初と最後のファイルを読むフレームに合わせる\n"
            "手入力: 右の数値を直接決める（数値を変えると、自動でこれになる）")

        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(style.px(8))
        grid.addWidget(style.label("ファイルの最初の番号"), 0, 0, 1, 2)
        grid.addWidget(self.first, 0, 2)
        grid.addLayout(style.row(self.zero, self.one, self.detected), 0, 3)
        grid.addWidget(self.use_shift, 1, 0)
        grid.addWidget(style.label("シーンでの開始フレーム"), 1, 1)
        grid.addWidget(self.start, 1, 2)
        grid.addWidget(self.use_loop, 2, 0)
        grid.addWidget(style.label("繰り返す枚数"), 2, 1)
        grid.addWidget(self.loop, 2, 2)
        grid.addWidget(self.use_clamp, 3, 0)
        grid.addWidget(self.clamp_mode, 3, 1)
        grid.addWidget(self.clamp_in, 3, 2)
        grid.addLayout(style.row(style.label("〜"), self.clamp_out), 3, 3)
        grid.setColumnStretch(3, 1)
        self.body.addLayout(grid)
        self.body.addLayout(style.row(
            self.restore_button, style.button("設定をクリア", self.clear)))
        self.mapping = style.label("", "strong")
        self.body.addWidget(self.mapping)

        self.rows = QtWidgets.QWidget()
        self.rows.setObjectName("rows")
        self.rows_layout = QtWidgets.QVBoxLayout(self.rows)
        self.rows_layout.setContentsMargins(*[style.px(6)] * 4)
        self.rows_layout.setSpacing(style.px(6))
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.rows)
        self.body.addWidget(scroll, 1)

        self.mixed = style.label("", "warning")
        self.mixed.setWordWrap(True)
        self.body.addWidget(self.mixed)
        self.status = style.label()
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self.apply_button = style.button("適用", self.apply, "primary")
        buttons = style.row(style.button("選択ノードで更新", self.refresh))
        buttons.addWidget(self.apply_button)
        self.body.addLayout(buttons)

        for box in (self.use_shift, self.use_loop, self.use_clamp):
            box.toggled.connect(self.update_preview)
        for spin in (self.clamp_in, self.clamp_out):
            spin.valueChanged.connect(lambda *_: self.clamp_mode.setCurrentIndex(MANUAL))
        for spin in (self.start, self.first, self.loop, self.clamp_in, self.clamp_out):
            spin.valueChanged.connect(self.update_preview)
        self.clamp_mode.currentIndexChanged.connect(self.update_preview)
        self.refresh()

    @staticmethod
    def _box(text, icon, tip):
        box = QtWidgets.QCheckBox(text)
        box.setIcon(hou.qt.Icon(icon))
        box.setIconSize(QtCore.QSize(style.px(18), style.px(18)))
        box.setToolTip(tip)
        return box

    @staticmethod
    def _spin(value, low=-1000000):
        spin = QtWidgets.QSpinBox()
        spin.setRange(low, 1000000)
        spin.setValue(value)
        return spin

    # -- 設定 ----------------------------------------------------------
    def checked_cards(self):
        return [card for card in self.cards if card.check.isChecked()]

    def source(self):
        """提案のもとにする連番。チェックした中で、最初に検出できたもの。"""
        return next((card.numbers for card in self.checked_cards() if card.numbers), [])

    def propose(self):
        """検出した値を入れる。検出できなければ、何も変えない設定にする。"""
        numbers = self.source()
        self.start.setValue(playback_range()[0])
        self.first.setValue(numbers[0] if numbers else 1)
        self.loop.setValue(length(numbers) if numbers else 60)
        self.use_shift.setChecked(bool(numbers))

    def clear(self):
        for box in (self.use_shift, self.use_loop, self.use_clamp):
            box.setChecked(False)

    def _follow_clamp(self, numbers):
        """プルダウンが「手入力」以外なら、クランプの範囲を今の設定に合わせる。"""
        self.clamp_mode.model().item(SEQUENCE).setEnabled(bool(numbers))
        mode = self.clamp_mode.currentIndex()
        if mode == SEQUENCE and not numbers and self.checked_cards():
            mode = PLAYBACK         # 連番が分からないものに変わった
        if mode == PLAYBACK:
            values = playback_range()
        elif mode == SEQUENCE and numbers:
            # 連番の最初と最後が、シーンのどのフレームになるかを逆算する
            offset = self.settings()["offset"] or 0
            values = numbers[0] + offset, numbers[-1] + offset
        else:
            return
        for widget, change, value in ((self.clamp_mode, self.clamp_mode.setCurrentIndex, mode),
                                      (self.clamp_in, self.clamp_in.setValue, values[0]),
                                      (self.clamp_out, self.clamp_out.setValue, values[1])):
            blocked = widget.blockSignals(True)
            change(value)
            widget.blockSignals(blocked)

    def settings(self):
        shift = self.start.value() - self.first.value() if self.use_shift.isChecked() else None
        return {
            "clamp": (self.clamp_in.value(), self.clamp_out.value())
                     if self.use_clamp.isChecked() else None,
            "offset": shift,
            "loop": self.loop.value() if self.use_loop.isChecked() else None,
            "first": self.first.value()}

    # -- 表示 ----------------------------------------------------------
    def refresh(self):
        """選択ノードから読み直し、連番を調べる。ディスクを調べるのはここだけ。"""
        self._load()
        self.propose()
        self.update_preview()

    def _load(self):
        while self.rows_layout.count():
            widget = self.rows_layout.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        self.cards = [Card(parm) for node in hou.selectedNodes() for parm in frame_parms(node)]
        for card in self.cards:
            card.check.toggled.connect(self.update_preview)
            self.rows_layout.addWidget(card)
        if not self.cards:
            self.rows_layout.addWidget(style.label(
                "$F の入ったパラメータがありません。\n"
                "ノードを選択して「選択ノードで更新」を押してください。"))
        self.rows_layout.addStretch(1)
        self.status.clear()

    def update_preview(self, *_):
        checked, numbers = self.checked_cards(), self.source()
        self._follow_clamp(numbers)
        settings = self.settings()
        shift, loop, clamp = (
            box.isChecked() for box in (self.use_shift, self.use_loop, self.use_clamp))
        self.start.setEnabled(shift)
        self.loop.setEnabled(loop)
        self.clamp_mode.setEnabled(clamp)
        self.clamp_in.setEnabled(clamp)
        self.clamp_out.setEnabled(clamp)
        self.detected.setText("検出: " + describe(numbers) if checked else "")
        self.restore_button.setEnabled(bool(numbers) and (
            not shift or (self.start.value(), self.first.value(), self.loop.value())
            != (playback_range()[0], numbers[0], length(numbers))))

        found = [card.numbers for card in checked if card.numbers]
        differ = len({n[0] for n in found}) > 1 or (loop and len({length(n) for n in found}) > 1)
        self.mixed.setText("最初の番号や枚数の違う連番が混ざっています。"
                           "同じものだけをチェックして、分けて適用してください。" if differ else "")
        self.mixed.setVisible(differ)

        valid = not clamp or self.clamp_in.value() <= self.clamp_out.value()
        self.apply_button.setText("{}個に適用".format(len(checked)) if checked else "適用")
        self.apply_button.setEnabled(
            bool(checked) and valid and build_expression(**settings) != "$F")
        if not valid:
            self.mapping.setText("クランプの開始が、終了より後になっています")
            return
        start, end = playback_range()
        now = int(hou.frame())
        self.mapping.setText("フレーム   " + "     ".join(
            "{} → {}".format(f, map_frame(f, **settings)) for f in sorted({start, now, end})))
        step = max(1, (end - start) // MAX_CHECK)
        mapping = [(f, map_frame(f, **settings)) for f in range(start, end + 1, step)]
        for card in self.cards:
            card.update_preview(settings, now, mapping)

    def enterEvent(self, event):
        """フレームを動かして戻ってきたら、プレビューを更新する。"""
        self.update_preview()
        super(FrameConverter, self).enterEvent(event)

    # -- 適用 ----------------------------------------------------------
    def apply(self):
        if not self.apply_button.isEnabled():
            return
        expr, done, errors = build_expression(**self.settings()), 0, []
        with hou.undos.group(TITLE):
            for card in self.checked_cards():
                parm = hou.parm(card.path)
                if parm is None:
                    continue
                try:
                    parm.set(convert(parm.unexpandedString(), expr))
                    done += 1
                except hou.Error as e:
                    errors.append("{}: {}".format(card.path, e.instanceMessage()))
        # 続けて押して二重にかからないよう、提案はせず、設定を空に戻す
        self._load()
        self.clear()
        self.update_preview()
        self.status.setText("\n".join(["{}個のパラメータを変換しました。".format(done)] + errors))


def show():
    return common.show_window(FrameConverter)
