# -*- coding: utf-8 -*-
"""
Sticky Note Pad

文章、文字の大きさ、色を決めて、選択ノードのそばにSticky Noteを作る。
$OS や `chs("sizex")` は、作るときにノードの値で埋める。すでにある付箋も直せる。
"""
import collections
import json
import os
import re
import unicodedata

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, notes, style
from ssetk.parms_on_sticky import changed_values

TITLE = "Sticky Note Pad"

TOGETHER, EACH = range(2)
MODES = ("1枚にまとめる", "ノードごとに1枚")
AUTO, TOP, BOTTOM, LEFT, RIGHT = "auto", "top", "bottom", "left", "right"
SIDES = ((AUTO, "自動"), (TOP, "上"), (BOTTOM, "下"), (LEFT, "左"), (RIGHT, "右"))
SIZES = (("小", 0.3), ("中", 1.0), ("大", 2.0), ("特大", 4.0))
# 見本のボタン。背景は透けて暗く見えるので、赤は文字のほうを明るくする
BACKGROUNDS = (("灰", "#525252"), ("黄", "#FFD54A"), ("ピンク", "#F2A0B0"), ("青", "#9CCBF2"),
               ("緑", "#A9D98F"), ("赤", "#C94F3D"), ("黒", "#111111"))
INKS = (("白", "#FFFFFF"), ("黄", "#FFD54A"), ("ピンク", "#F2A0B0"), ("青", "#9CCBF2"),
        ("緑", "#A9D98F"), ("赤", "#FF6B57"), ("黒", "#000000"))
AUTO_INKS = ("#D6D6D6", "#000000")      # 文字の色が「自動」のとき、読みやすいほうを使う
DEFAULTS = {
    "background": BACKGROUNDS[0][1], "draw_background": True, "ink": AUTO,
    "reset": False,     # 作ったあと、入力欄を空にするか
    # まとめるときと、ノードごとのときで、別々に覚える
    "size": [2.0, 0.3], "side": [TOP, AUTO],
}


# ----------------------------------------------------------------------
# 変数の展開
# ----------------------------------------------------------------------
# \$ と \`（そのままの文字）、`式`、${変数}、$変数（:r などの修飾も）
TOKEN = re.compile(r"\\([$`])|`([^`\n]*)`|\$\{[A-Za-z_]\w*\}|\$[A-Za-z_]\w*(?::[hrte]\b)*", re.ASCII)
PARM = re.compile(r"""\bch(?:s|f|sraw)?\s*\(\s*["']([^"'$`]+)["']""", re.ASCII)
# 書いている途中に動かしてはいけない式
RUNS = re.compile(r"\b(?:system|run|pythonexprs?)\s*\(", re.ASCII)


def has_tokens(text):
    return any(m.group(1) is None for m in TOKEN.finditer(text))


def needs_node(text):
    """ノードによって結果が変わる書き方があるか。"""
    return any(m.group(2) is not None or m.group() in ("$OS", "${OS}")
               or m.group().startswith("$OS:") for m in TOKEN.finditer(text))


def expand(text, node, preview=False):
    """nodeの値で変数と式を埋め、(文章, 埋められなかったものの説明の一覧) を返す。

    Houdiniは間違いを知らせずに空にするので、ここで調べる。埋められないものは元のまま残す。
    """
    problems = []

    def value(match):
        token, escaped, expression = match.group(), match.group(1), match.group(2)
        if escaped:
            return escaped
        if expression is not None:
            if preview and RUNS.search(expression):
                return token
            missing = [name for name in PARM.findall(expression) if node.parm(name) is None]
            if missing:
                problems.append("{} がありません".format("、".join(missing)))
                return token
            try:
                hou.hscriptExpression(expression)
            except hou.Error:
                problems.append("{} は正しい式ではありません".format(token))
                return token
            return hou.text.expandString(token)     # 入力がないときなど、空が正しいこともある
        result = hou.text.expandString(token)
        if not result:
            problems.append("{} の値がありません".format(token))
            return token
        return result

    before = hou.pwd()
    hou.setPwd(node)
    try:
        return TOKEN.sub(value, text), problems
    finally:
        hou.setPwd(before)


def escape(text):
    """expandで元に戻る形にする。すでにある付箋の $ が、変数として埋まらないように。"""
    return re.sub(r"([$`])", r"\\\1", text) if TOKEN.search(text) else text


# ----------------------------------------------------------------------
# 大きさと位置
# ----------------------------------------------------------------------
GAP = 0.4
BAR = 0.23              # 付箋の上の帯。大きさに含まれず、上に足して描かれる
DEFAULT_SCALE = 0.22     # 文字の大きさが0（Houdiniの標準）の付箋の、実際の大きさ
NAME_SIZE = 0.22        # ノードの右に出る名前の、文字の大きさ
AUTO_SIDES = (RIGHT, LEFT, TOP, BOTTOM)


def text_width(text):
    """文字の大きさを1としたときの幅。Houdini 20.5の付箋で測った値に合わせている。"""
    font = QtGui.QFont("Source Sans Pro")
    font.setPixelSize(100)
    wide = [unicodedata.east_asian_width(c) not in ("Na", "N") for c in text]
    narrow = "".join(c for c, w in zip(text, wide) if not w)
    return QtGui.QFontMetricsF(font).horizontalAdvance(narrow) / 100.0 + sum(wide) * 1.05


def note_size(text, scale):
    """文章がちょうど入る、付箋の大きさ。"""
    lines, scale = text.split("\n"), scale or DEFAULT_SCALE
    width = max(max(text_width(line) for line in lines) * 1.02 + 0.4, 2.0)
    return width * scale + 0.1, (len(lines) * 1.26 + 0.5) * scale + 0.1


def item_rect(item):
    (x, y), (w, h) = item.position(), item.size()
    return x, y, x + w, y + h


def note_rect(note):
    """帯も含めた、付箋の範囲。"""
    left, bottom, right, top = item_rect(note)
    return left, bottom, right, top + BAR


def node_rect(node):
    """名前の表示も含めた、ノードの範囲。"""
    left, bottom, right, top = item_rect(node)
    name = max(text_width(node.name()), text_width(node.type().description()))
    return left, bottom, right + name * NAME_SIZE + 0.15, top


def around(rects):
    lefts, bottoms, rights, tops = zip(*rects)
    return min(lefts), min(bottoms), max(rights), max(tops)


def beside(rect, single, size, side):
    """rectのとなりの、付箋の範囲。"""
    (left, bottom, right, top), (w, h) = rect, size
    # 横に置くとき、1個なら高さの中央を、2個以上なら上をそろえる
    y = (bottom + top - h) / 2.0 if single else top - h
    x, y = {TOP: (left, top + GAP), BOTTOM: (left, bottom - GAP - h),
            LEFT: (left - GAP - w, y), RIGHT: (right + GAP, y)}[side]
    return x, y, x + w, y + h


def hit(rect, blocks):
    """重なっている最初のもの。"""
    return next((b for b in blocks if rect[0] < b[2] and b[0] < rect[2]
                 and rect[1] < b[3] and b[1] < rect[3]), None)


def dodge(rect, side, blocks):
    """重なるものがなくなるまで、sideのほうへずらす。"""
    left, bottom, right, top = rect
    w, h, gap = right - left, top - bottom, GAP / 2.0
    block = hit(rect, blocks)
    while block:
        left, bottom = {TOP: (left, block[3] + gap), BOTTOM: (left, block[1] - gap - h),
                        LEFT: (block[0] - gap - w, bottom), RIGHT: (block[2] + gap, bottom)}[side]
        rect = left, bottom, left + w, bottom + h
        block = hit(rect, blocks)
    return rect


def arrange(network, jobs, side):
    """[(ノードの一覧, 帯も含めた付箋の大きさ), ...] の、それぞれの付箋の範囲を決める。

    上下左右を選んだときは、必ずその側に置き、ほかの付箋だけをよける。
    自動のときは、ノードにも重ならない側を探す。
    """
    others = [note_rect(n) for n in network.stickyNotes()]
    targets = [(around([node_rect(n) for n in nodes]), len(nodes) == 1, size) for nodes, size in jobs]
    placed = []
    if side != AUTO:
        for target in targets:
            placed.append(dodge(beside(*target, side=side), side, others + placed))
        return placed

    blocks = others + [node_rect(n) for n in network.children()]
    for one in AUTO_SIDES:      # できれば全部を同じ側にそろえる
        rects = [beside(*target, side=one) for target in targets]
        if not any(hit(r, blocks + rects[:i]) for i, r in enumerate(rects)):
            return rects
    for target in targets:
        free = [r for r in (beside(*target, side=one) for one in AUTO_SIDES) if not hit(r, blocks + placed)]
        placed.append(free[0] if free else dodge(beside(*target, side=RIGHT), RIGHT, others + placed))
    return placed


# ----------------------------------------------------------------------
# 対象と作成
# ----------------------------------------------------------------------
# network: 作る場所、nodes: 選択ノード（選んだ順）、notes: 選択中の付箋、center: 表示の中央
Target = collections.namedtuple("Target", "network nodes notes center")


def find_target():
    """見えているネットワークの選択を調べる。ネットワークエディタがなければ None。"""
    editors = [p for p in hou.ui.paneTabs()
               if p.type() == hou.paneTabType.NetworkEditor and p.isCurrentTab()]
    if not editors:
        return None
    selected = hou.selectedItems()
    parents = [item.parent() for item in selected[-1:]]
    editor = next((e for e in editors if e.pwd() in parents), editors[0])
    network = editor.pwd()
    return Target(network, [n for n in hou.selectedNodes() if n.parent() == network],
                  [n for n in network.stickyNotes() if n.isSelected()], editor.visibleBounds().center())


def make_jobs(target, mode):
    """[(ノードの一覧, 値を拾うノード), ...]。付箋1枚が1つ。"""
    if not target.nodes:
        return [([], target.network)]
    if mode == EACH:
        return [([node], node) for node in target.nodes]
    return [(target.nodes, target.nodes[0])]


def _color(name):
    color = QtGui.QColor(name)
    return hou.Color(color.redF(), color.greenF(), color.blueF())


def _name(color):
    """hou.Color を "#rrggbb" にする。"""
    return QtGui.QColor.fromRgbF(*[min(max(v, 0.0), 1.0) for v in color.rgb()]).name()


def network_color():
    """ネットワークエディタの背景の色。Houdiniの配色（DarkやLight）で変わる。"""
    try:
        return hou.qt.getColor("NetworkBackground").name()
    except (AttributeError, hou.Error):     # hythonには画面がない
        return "#313131"


def seen(name):
    """付箋の背景は透けるので、ネットワークエディタで見える色にする（Houdini 20.5で測った割合）。"""
    front, back = QtGui.QColor(name).getRgb()[:3], QtGui.QColor(network_color()).getRgb()[:3]
    return QtGui.QColor(*[int(f * 0.7 + b * 0.3) for f, b in zip(front, back)]).name()


def contrast(one, other):
    """2つの色の明るさの比（WCAGのコントラスト比）。"""
    def light(name):
        values = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                  for v in QtGui.QColor(name).getRgbF()[:3]]
        return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2] + 0.05
    low, high = sorted((light(one), light(other)))
    return high / low


def behind(look):
    """文字の後ろに見える色。"""
    return seen(look["background"]) if look["draw_background"] else network_color()


def ink_color(look):
    """文字の色。「自動」なら、後ろの色の上で読みやすいほうにする。"""
    if look["ink"] != AUTO:
        return look["ink"]
    back = behind(look)
    return max(AUTO_INKS, key=lambda name: contrast(name, back))


def _paint(note, look, scale):
    note.setTextSize(scale)
    # 変えていない色は、"#rrggbb" に丸めた値で上書きしない
    ink = ink_color(look)
    if _name(note.textColor()) != ink.lower():
        note.setTextColor(_color(ink))
    if _name(note.color()) != look["background"].lower():
        note.setColor(_color(look["background"]))
    note.setDrawBackground(look["draw_background"])


def create(target, jobs, texts, look, scale, side):
    """付箋を作って返す。途中で失敗したら、作った分を消してから hou.Error を出す。"""
    sizes = [(w, h + BAR) for w, h in (note_size(text, scale) for text in texts)]
    if target.nodes:
        rects = arrange(target.network, [(nodes, size) for (nodes, _), size in zip(jobs, sizes)], side)
    else:
        (x, y), (w, h) = target.center, sizes[0]
        rects = [dodge((x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0), BOTTOM,
                       [note_rect(n) for n in target.network.stickyNotes()])]
    made = []
    with hou.undos.group(TITLE):
        try:
            for text, (left, bottom, right, top) in zip(texts, rects):
                note = target.network.createStickyNote()
                made.append(note)
                note.setText(text)
                _paint(note, look, scale)
                note.setBounds(hou.BoundingRect(left, bottom, right, top - BAR))
        except hou.Error:
            for note in made:
                note.destroy()
            raise
    return made


def rewrite(note, text, look, scale):
    """すでにある付箋を書きかえる。左上は動かさない。"""
    with hou.undos.group(TITLE):
        closed = note.isMinimized()
        if closed:
            note.setMinimized(False)
        old_text, old_scale, (left, bottom, right, top) = note.text(), note.textSize(), item_rect(note)
        if (text, scale) != (old_text, old_scale):
            fit, size = note_size(old_text, old_scale), (right - left, top - bottom)
            need = note_size(text, scale)
            if any(abs(a - b) > 0.01 for a, b in zip(fit, size)):   # 手で大きさを決めた付箋は、縮めない
                need = [max(a, b) for a, b in zip(need, size)]
            note.setBounds(hou.BoundingRect(left, top - need[1], left + need[0], top))
        note.setText(text)
        _paint(note, look, scale)
        if closed:
            note.setMinimized(True)


# ----------------------------------------------------------------------
# 設定の保存
# ----------------------------------------------------------------------
def look_path():
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"), "ssetk_sticky_note_pad.json")


def _is_color(value):
    return isinstance(value, str) and QtGui.QColor(value).isValid()


# 読んだ値が正しいかを確かめる関数
CHECKS = {
    "background": _is_color,
    "draw_background": lambda v: isinstance(v, bool),
    "ink": lambda v: v == AUTO or _is_color(v),
    "reset": lambda v: isinstance(v, bool),
    "size": lambda v: len(v) == 2 and all(0 <= float(n) <= 100 for n in v),
    "side": lambda v: len(v) == 2 and all(s in dict(SIDES) for s in v),
}


def load_look():
    """前回の大きさ、色、場所。読めない項目は初期値にする。"""
    look = json.loads(json.dumps(DEFAULTS))
    try:
        with open(look_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return look
    for key, check in CHECKS.items():
        try:
            if check(data[key]):
                look[key] = data[key]
        except (KeyError, TypeError, ValueError):
            pass
    return look


def save_look(look):
    path = look_path()
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(look, f, indent=2)
        os.replace(path + ".tmp", path)
    except OSError:
        pass        # 覚えられなくても、付箋は作れる


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
_draft = [""]       # 作らずに閉じたときの文章


def _dye(widget, color):
    """見本のボタンに色を付ける。"""
    widget.setStyleSheet(
        "QPushButton { background: %s; color: %s; border: 2px solid #4A4A4A; border-radius: 5px; padding: 0px; }"
        "QPushButton:hover { border-color: #A0A0A0; }"
        "QPushButton:checked { border-color: %s; }" % (
            color, max(AUTO_INKS, key=lambda name: contrast(name, color)), style.ACCENT))


def _sample(text, tip, function, color="#363636", width=31):
    widget = style.button(text, function)
    widget.setFixedSize(style.px(width), style.px(26))
    widget.setCheckable(True)
    widget.setToolTip(tip)
    _dye(widget, color)
    return widget


def _form():
    """左に項目名、右にボタンを並べる表。"""
    form = QtWidgets.QGridLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(style.px(8))
    form.setVerticalSpacing(style.px(8))
    form.setColumnMinimumWidth(0, style.px(44))
    form.setColumnStretch(1, 1)
    return form


def _add_line(form, text, layout):
    line = form.rowCount()
    form.addWidget(style.label(text), line, 0)
    form.addLayout(layout, line, 1)


class StickyNotePad(style.Window):
    def __init__(self, parent=None):
        super(StickyNotePad, self).__init__(TITLE, 420, 460, parent)
        self.look = load_look()     # 新しく作るときの見た目
        self.target = None
        self.note = None            # 直している付箋。新しく作るときは None
        self.note_look = None       # 直している付箋の見た目（sizeは数字1つ）
        self.loaded = None          # 読み込んだときの (文章, 見た目)
        self.made_text = None       # 付箋にしたあと、入力欄に残した文章
        self.chosen_mode = None     # 手で選んだ作り方。None なら文章から決める
        self._following = False

        self.heading = style.label("", "accent")
        self.heading.setWordWrap(True)
        self.load_button = style.button("選んだ付箋を読み込む", self.load_picked, "chip")
        self.new_button = style.button("新しく作る", self.start_new, "chip")
        head = QtWidgets.QHBoxLayout()
        head.addWidget(self.heading, 1)
        head.addWidget(self.load_button)
        head.addWidget(self.new_button)
        self.body.addLayout(head)

        # 文章
        self.editor = QtWidgets.QPlainTextEdit()
        self.editor.setPlaceholderText("付箋に書く文章")
        self.editor.setTabChangesFocus(True)
        self.editor.setMinimumHeight(style.px(90))
        self.body.addWidget(self.editor, 1)
        self.expanded = style.label()
        self.expanded.setTextFormat(QtCore.Qt.PlainText)
        self.expanded.setWordWrap(True)
        self.body.addWidget(self.expanded)
        self.warning = style.label("", "warning")
        self.warning.setTextFormat(QtCore.Qt.PlainText)
        self.warning.setWordWrap(True)
        self.body.addWidget(self.warning)
        self.insert_button = style.button("変数を入れる", self.open_menu)
        self.reset_box = QtWidgets.QCheckBox("作成後に入力欄をリセット")
        self.reset_box.setStyleSheet("QCheckBox { color: #7E7E7E; }")
        self.reset_box.setChecked(self.look["reset"])
        self.reset_box.toggled.connect(lambda on: self.look.update(reset=on))
        line = style.row(self.insert_button)
        line.addWidget(self.reset_box)
        self.body.addLayout(line)

        # 見た目
        form = _form()
        self.size_group, sizes = style.segments(
            [name for name, _ in SIZES], -1, lambda i: self.set_scale(SIZES[i][1]))
        self.scale = QtWidgets.QDoubleSpinBox()
        self.scale.setRange(0.0, 100.0)
        self.scale.setSpecialValueText("標準")
        self.scale.setDecimals(2)
        self.scale.setSingleStep(0.1)
        self.scale.setFixedWidth(style.px(76))
        self.scale.valueChanged.connect(lambda *_: self.set_scale(self.scale.value()))
        sizes.addSpacing(style.px(8))
        sizes.addWidget(self.scale)
        _add_line(form, "大きさ", sizes)
        # 先頭が「なし」と「自動」、末尾が好きな色
        self.back_buttons = [_sample("なし", "背景なし", lambda: self.set_look(draw_background=False), width=44)]
        self.back_buttons += [_sample("", name, lambda c=c: self.set_look(background=c, draw_background=True), seen(c))
                              for name, c in BACKGROUNDS]
        self.back_buttons.append(_sample("…", "ほかの色を選ぶ", self.choose_background))
        self.ink_buttons = [_sample("自動", "背景に合わせて、読みやすい白か黒にする",
                                    lambda: self.set_look(ink=AUTO), width=44)]
        self.ink_buttons += [_sample("", name, lambda c=c: self.set_look(ink=c), c) for name, c in INKS]
        self.ink_buttons.append(_sample("…", "ほかの色を選ぶ", self.choose_ink))
        _add_line(form, "背景", style.row(*self.back_buttons))
        _add_line(form, "文字", style.row(*self.ink_buttons))
        self.body.addLayout(form)

        # 作り方と場所（直すときは使わない）
        self.placing = QtWidgets.QWidget()
        self.placing.setObjectName("plain")
        placing = _form()
        self.placing.setLayout(placing)
        self.mode_group, modes = style.segments(MODES, TOGETHER, self.choose_mode)
        _add_line(placing, "作り方", modes)
        self.side_group, sides = style.segments([name for _, name in SIDES], 0, self.choose_side)
        self.side_group.button(0).setToolTip("右、左、上、下の順に、ほかのノードや付箋と重ならない場所を探す")
        _add_line(placing, "場所", sides)
        self.body.addWidget(self.placing)

        self.status = style.label("", "hint")
        self.status.setWordWrap(True)
        self.close_button = style.button("閉じる", self.close)
        self.run_button = style.button("", self.run, "primary")
        self.run_button.setToolTip("Ctrl+Enter")
        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.close_button)
        foot.addWidget(self.run_button)
        self.body.addLayout(foot)

        self.shortcuts = [QtWidgets.QShortcut(QtGui.QKeySequence(key), self, self.run)
                          for key in ("Ctrl+Return", "Ctrl+Enter")]
        self.timer = QtCore.QTimer(self)        # 書いている途中は、少し待ってから調べる
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.refresh)
        self.editor.textChanged.connect(self.text_changed)

        self.editor.setPlainText(_draft[0])
        self.follow_selection()
        self.editor.setFocus()

    # -- 選択を追いかける ----------------------------------------------
    def showEvent(self, event):
        super(StickyNotePad, self).showEvent(event)
        if not self._following:
            hou.ui.addSelectionCallback(self.follow)
            self._following = True

    def hideEvent(self, event):
        super(StickyNotePad, self).hideEvent(event)
        self.timer.stop()
        if self._following:
            hou.ui.removeSelectionCallback(self.follow)
            self._following = False
        if self.note is None:
            text = self.editor.toPlainText()
            _draft[0] = "" if text == self.made_text else text
        save_look(self.look)

    def follow(self, selection):        # Houdiniが名前付きで渡すので、引数の名前は変えない
        self.follow_selection()

    def enterEvent(self, event):
        """フレームや階層を変えて戻ってきたら、調べ直す。"""
        self.follow_selection()
        super(StickyNotePad, self).enterEvent(event)

    def follow_selection(self):
        """付箋が1枚だけ選ばれたら読み込む。書きかけの文章があるときは、消さずに残す。"""
        self.look_again()
        if not self.is_changed():
            picked = self.picked_note()
            if picked is not None and picked != self.note:
                self.load_note(picked)
            elif picked is None and self.note is not None:
                self.start_new()
        self.refresh()

    def look_again(self):
        """開いている間に、選択や階層が変わったり、ノードや付箋が消えたりするので調べ直す。"""
        self.target = find_target()
        if self.note is not None and not self.note_exists():
            self.note = None        # 直していた付箋が消えた。文章は残す

    def picked_note(self):
        target = self.target
        return target.notes[0] if target and len(target.notes) == 1 and not target.nodes else None

    def note_exists(self):
        try:
            self.note.text()
            return True
        except hou.ObjectWasDeleted:
            return False

    def is_changed(self):
        if self.note is None:
            return bool(self.editor.toPlainText())
        return (self.editor.toPlainText(), self.note_look) != self.loaded

    # -- 直す付箋 ------------------------------------------------------
    def load_picked(self):
        note = self.picked_note()
        if note is not None:
            self.load_note(note)
        self.refresh()

    def load_note(self, note):
        self.note = note
        self.note_look = {
            "background": _name(note.color()), "draw_background": note.drawBackground(),
            "ink": AUTO, "size": note.textSize(),
        }
        if _name(note.textColor()) != ink_color(self.note_look).lower():    # 自動と同じ色なら、自動のまま
            self.note_look["ink"] = _name(note.textColor())
        self.editor.setPlainText(escape(note.text()))
        self.loaded = self.editor.toPlainText(), dict(self.note_look)
        self.status.setText("")

    def start_new(self):
        self.note = None
        self.editor.setPlainText("")
        self.status.setText("")
        self.refresh()

    # -- 設定 ----------------------------------------------------------
    def current_look(self):
        return self.look if self.note is None else self.note_look

    def mode(self):
        if self.chosen_mode is not None:
            return self.chosen_mode
        return EACH if needs_node(self.editor.toPlainText()) else TOGETHER

    def current_scale(self):
        return self.look["size"][self.mode()] if self.note is None else self.note_look["size"]

    def set_scale(self, value):
        if self.note is None:
            self.look["size"][self.mode()] = value
        else:
            self.note_look["size"] = value
        self.refresh()

    def set_look(self, **values):
        self.current_look().update(values)
        self.refresh()

    def choose_background(self):
        color = QtWidgets.QColorDialog.getColor(QtGui.QColor(self.current_look()["background"]), self, "背景の色")
        if color.isValid():
            self.set_look(background=color.name(), draw_background=True)
        self.refresh()      # やめたときも、ボタンの選択を戻す

    def choose_ink(self):
        color = QtWidgets.QColorDialog.getColor(QtGui.QColor(ink_color(self.current_look())), self, "文字の色")
        if color.isValid():
            self.set_look(ink=color.name())
        self.refresh()

    def choose_mode(self, mode):
        self.chosen_mode = mode
        self.refresh()

    def choose_side(self, index):
        self.look["side"][self.mode()] = SIDES[index][0]
        self.refresh()

    # -- 変数を入れる --------------------------------------------------
    def build_menu(self):
        menu = QtWidgets.QMenu(self)
        for label, code in (("ノードの名前", "$OS"), ("親の名前", '`opname("..")`'),
                            ("入力につながるノードの名前", '`opinput(".", 0)`'), (None, None),
                            ("シーンの名前", "$HIPNAME"), ("フレーム番号（4桁）", "$F4"),
                            ("プロジェクトのフォルダ", "$JOB")):
            if label is None:
                menu.addSeparator()
            else:
                menu.addAction("{}\t{}".format(label, code), lambda code=code: self.insert(code))
        menu.addSeparator()
        parms = menu.addMenu("パラメータの値")
        nodes = self.target.nodes if self.target else []
        if nodes:
            for name, value in list(changed_values(nodes[0]).items())[:25]:
                shown = value.replace("\n", " ").replace("&", "&&")
                shown = shown[:30] + "…" if len(shown) > 30 else shown
                parms.addAction("{}\t{}".format(name, shown),
                                lambda name=name: self.insert('`chs("{}")`'.format(name)))
            parms.addSeparator()
        parms.addAction("名前を書く…", self.insert_parm)
        return menu

    def open_menu(self):
        menu = self.build_menu()
        menu.exec_(self.insert_button.mapToGlobal(QtCore.QPoint(0, self.insert_button.height())))
        menu.deleteLater()

    def insert(self, code):
        self.editor.insertPlainText(code)
        self.editor.setFocus()

    def insert_parm(self):
        """名前の部分を選んだ状態にして、すぐ書けるようにする。"""
        name = "パラメータ名"
        self.insert('`chs("{}")`'.format(name))
        cursor = self.editor.textCursor()
        cursor.movePosition(QtGui.QTextCursor.Left, QtGui.QTextCursor.MoveAnchor, 3)
        cursor.movePosition(QtGui.QTextCursor.Left, QtGui.QTextCursor.KeepAnchor, len(name))
        self.editor.setTextCursor(cursor)

    # -- 表示 ----------------------------------------------------------
    def text_changed(self):
        self.status.setText("")
        self.timer.start()

    def expand_all(self, preview=False):
        """(作る付箋の一覧, それぞれの文章, 埋められないものの説明) を返す。"""
        text = self.editor.toPlainText()
        if self.note is None:
            jobs = make_jobs(self.target, self.mode())
        else:
            jobs = [([], self.note.parent())]
        texts, problems = [], []
        for _, node in jobs:
            expanded, wrong = expand(text, node, preview)
            texts.append(expanded)
            problems += ["{}: {}".format(node.name(), p) for p in wrong]
        return jobs, texts, problems

    def describe_target(self):
        if self.note is not None:
            return "選んだ付箋を直しています"
        if self.target is None:
            return "ネットワークエディタを開いてください"
        count = len(self.target.nodes)
        if not count:
            return "ネットワークの表示の中央に作ります"
        side = dict(SIDES)[self.look["side"][self.mode()]]
        place = "そば" if side == "自動" else side
        if self.mode() == EACH and count > 1:
            return "選択した{}個のノードの{}に、1枚ずつ作ります".format(count, place)
        return "選択した{}個のノードの{}に作ります".format(count, place)

    def refresh(self):
        self.look_again()
        text, look, scale = self.editor.toPlainText(), self.current_look(), self.current_scale()
        new = self.note is None
        picked = self.picked_note()
        self.heading.setText(self.describe_target())
        self.load_button.setVisible(picked is not None and picked != self.note)
        self.new_button.setVisible(not new)
        self.placing.setVisible(new)
        self.reset_box.setVisible(new)
        self.run_button.setText("付箋を作る" if new else "書きかえる")

        problems = []
        self.expanded.hide()
        if (self.target or not new) and has_tokens(text):
            jobs, texts, problems = self.expand_all(preview=True)
            lines = texts[0].split("\n")
            self.expanded.setText("{} の場合:\n{}".format(
                jobs[0][1].name(), "\n".join(lines[:4] + (["…"] if len(lines) > 4 else []))))
            self.expanded.show()
        shown = problems[:4] + (["ほか{}件".format(len(problems) - 4)] if len(problems) > 4 else [])
        if problems:
            shown.append("$ をそのまま書くときは \\$ とします")
        self.warning.setText("\n".join(shown))
        self.warning.setVisible(bool(problems))
        self.run_button.setEnabled(bool(text.strip()) and not problems and bool(self.target or not new))

        # 選んでいる設定を、ボタンに出す
        self.size_group.setExclusive(False)
        for i, (_, value) in enumerate(SIZES):
            self.size_group.button(i).setChecked(abs(value - scale) < 0.001)
        self.size_group.setExclusive(True)
        if abs(self.scale.value() - scale) >= 0.001:        # 入力中の数字は書きかえない
            self.scale.blockSignals(True)
            self.scale.setValue(scale)
            self.scale.blockSignals(False)
        self.show_color(self.back_buttons, BACKGROUNDS, look["background"] if look["draw_background"] else None, seen)
        self.show_color(self.ink_buttons, INKS, look["ink"] if look["ink"] != AUTO else None, str)
        self.mode_group.button(self.mode()).setChecked(True)
        self.side_group.button([s for s, _ in SIDES].index(self.look["side"][self.mode()])).setChecked(True)

        # 入力欄を、付箋の見た目にする
        self.editor.setStyleSheet(
            "QPlainTextEdit { background: %s; color: %s; font-size: %dpx; border: 1px solid #4A4A4A; }" % (
                behind(look), ink_color(look), style.px(int(min(14 + 5 * scale, 32)))))

    @staticmethod
    def show_color(buttons, samples, color, shown):
        """選んでいる色のボタンだけを選択状態にする。見本にない色は、末尾のボタンに出す。"""
        names = [c.lower() for _, c in samples]
        if color is None:
            chosen = 0
        else:
            chosen = names.index(color.lower()) + 1 if color.lower() in names else len(buttons) - 1
        for i, widget in enumerate(buttons):
            widget.setChecked(i == chosen)
        _dye(buttons[-1], shown(color) if chosen == len(buttons) - 1 else "#363636")

    # -- 実行 ----------------------------------------------------------
    def run(self):
        self.timer.stop()
        if self.note is not None and not self.note_exists():
            self.refresh()
            self.status.setText("直していた付箋がなくなりました。このまま新しく作れます")
            return
        self.refresh()
        if not self.run_button.isEnabled():
            return
        jobs, texts, problems = self.expand_all()
        if problems:
            self.warning.setText("\n".join(problems[:4]))
            self.warning.show()
            return
        try:
            if self.note is not None:
                rewrite(self.note, texts[0], self.note_look, self.note_look["size"])
                self.load_note(self.note)
                done = "書きかえました"
            else:
                mode = self.mode()
                made = create(self.target, jobs, texts, self.look, self.look["size"][mode], self.look["side"][mode])
                save_look(self.look)
                if self.look["reset"]:
                    self.editor.setPlainText("")
                self.made_text = self.editor.toPlainText()
                done = "{}枚作りました".format(len(made))
        except hou.Error as e:
            common.message("この階層の付箋は変更できませんでした。ロックされたHDAの中では作れません。\n\n{}".format(
                e.instanceMessage() or e), TITLE, error=True)
            return
        self.refresh()
        self.status.setText(done)
        self.editor.setFocus()


def show():
    return common.show_window(StickyNotePad)
