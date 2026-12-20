# -*- coding: utf-8 -*-
"""
Node Renamer

選択ノードの名前を、プレビューを見ながらまとめて変える。
画面の文字は、右上のボタンで日本語と英語を切り替えられる（TEXT に両方を書く）。
"""
import json
import os
import re

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, style

TITLE = "Node Renamer"
LANGUAGES = ("ja", "en")
LANGUAGE_LABELS = ("日本語", "EN")
CASES = ("none", "lower", "upper", "camel", "snake")
INDEX_TYPES = ("number", "alpha_lower", "alpha_upper")
SEPARATORS = ("", "_", "-", ".")
# Houdiniのノード名に使える文字。数字と . だけの名前は使えない
VALID_NAME = re.compile(r"(?!\d[\d.]*\Z)[A-Za-z0-9_][A-Za-z0-9_.-]*\Z")

# 名前: (日本語, 英語)
TEXT = {
    "title": ("変更後の名前を確認", "Rename Preview"),
    "original": ("元の名前", "Original"),
    "preview": ("変更後", "Preview"),
    "prefix": ("先頭に足す文字", "Prefix"),
    "remove_first": ("先頭から削る文字数", "Remove first N chars"),
    "suffix": ("末尾に足す文字", "Suffix"),
    "remove_last": ("末尾から削る文字数", "Remove last N chars"),
    "search": ("検索", "Search"),
    "replace": ("置換", "Replace"),
    "regex": ("正規表現", "Regex"),
    "trailing": ("末尾の数字を削る", "Remove Trailing Numbers"),
    "trailing_none": ("しない", "None"),
    "trailing_digits": ("数字だけ", "Digits Only"),
    "trailing_optional": ("_ と数字", "'_' + Digits"),
    "trailing_note": ("末尾の数字は、内部で正規表現を使って削ります。",
                      "Note: Trailing number removal uses regular expressions internally."),
    "case": ("大文字と小文字", "Case"),
    "case_none": ("そのまま", "none"),
    "case_lower": ("小文字", "lower"),
    "case_upper": ("大文字", "upper"),
    "case_camel": ("camel", "camel"),
    "case_snake": ("snake", "snake"),
    "use_index": ("連番を付ける", "Use Index"),
    "index_type": ("連番の種類", "Index Type"),
    "type_number": ("数字", "Number"),
    "type_lower": ("英字 (a, b, c)", "Alphabet (a, b, c)"),
    "type_upper": ("英字 (A, B, C)", "Alphabet (A, B, C)"),
    "order": ("連番の順番", "Index Order"),
    "order_selection": ("選択した順", "Selection Order"),
    "order_left": ("ネットワークの左 → 右", "Network Left → Right"),
    "order_name": ("名前順", "Alphabetical"),
    "start": ("開始番号", "Start Index"),
    "padding": ("桁数", "Padding"),
    "index_prefix": ("連番の前の文字", "Index Prefix"),
    "index_suffix": ("連番の後の文字", "Index Suffix"),
    "separator": ("連番の区切り", "Index Separator"),
    "separator_none": ("なし", "None"),
    "apply": ("適用", "Apply"),
    "no_selection": ("ノードを選択してください", "Select one or more nodes first."),
    "no_nodes": ("対象のノードがありません。ノードを選択して、開き直してください。",
                 "The nodes no longer exist. Select nodes and open this tool again."),
    "bad_regex": ("正規表現が正しくありません: {}", "Invalid regular expression: {}"),
    "empty": ("{} の名前が空になります。", "The new name of {} would be empty."),
    "invalid": ("「{}」は、ノード名に使えません。使えるのは半角英数字と _ - . です"
                "（先頭の - と . 、数字と . だけの名前は不可）。",
                "\"{}\" is not a valid node name. Use letters, digits, _ - and . "
                "(not starting with - or ., and not only digits and dots)."),
    "duplicate": ("「{}」が重複しています。", "Duplicate name: {}"),
    "exists": ("「{}」は、選択していないノードが使っています。",
               "{} is already used by a node that is not selected."),
    "done": ("{}個の名前を変更しました。", "Renamed {} node(s)."),
    "failed": ("名前を変更できなかったので、元に戻しました。\n{}",
               "Could not rename, so the original names were restored.\n{}"),
}


# ----------------------------------------------------------------------
# 名前の計算
# ----------------------------------------------------------------------
def letters(number):
    """1, 2, ... 26, 27 を a, b, ... z, aa にする。"""
    text = ""
    while number > 0:
        number, rest = divmod(number - 1, 26)
        text = chr(ord("a") + rest) + text
    return text


def build_name(name, settings, position):
    """position は、連番の何番目か（0から）。"""
    count = settings["remove_prefix_count"]
    if count > 0:
        name = name[count:]
    count = settings["remove_suffix_count"]
    if count > 0:
        name = name[:-count]

    if settings["trailing_mode"] == 1:
        name = re.sub(r"\d+$", "", name)
    elif settings["trailing_mode"] == 2:
        name = re.sub(r"_?\d+$", "", name)

    if settings["search"]:
        if settings["use_regex"]:
            name = re.sub(settings["search"], settings["replace"], name)
        else:
            name = name.replace(settings["search"], settings["replace"])

    case = settings["case"]
    if case == "lower":
        name = name.lower()
    elif case == "upper":
        name = name.upper()
    elif case == "camel":
        name = "".join(word.capitalize() for word in re.split("_| ", name))
    elif case == "snake":
        name = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()

    if settings["use_index"]:
        if settings["index_type"] == "number":
            index = str(settings["start_index"] + position).zfill(settings["padding"])
        else:       # 英字のときは開始番号を使わず、いつも a から
            index = letters(position + 1)
            if settings["index_type"] == "alpha_upper":
                index = index.upper()
        name = "".join((name, settings["index_sep"], settings["index_prefix"],
                        index, settings["index_suffix"]))
    return settings["prefix"] + name + settings["suffix"]


def build_names(names, settings):
    return [build_name(name, settings, i) for i, name in enumerate(names)]


def find_problem(nodes, names):
    """適用できない理由を (行, TEXTの名前, 文に入れる値) で返す。なければ None。"""
    renamed = {node.path() for node in nodes}
    used = set()
    for row, (node, name) in enumerate(zip(nodes, names)):
        if not name:
            return row, "empty", node.name()
        if not VALID_NAME.match(name):
            return row, "invalid", name
        parent = node.parent()
        if (parent.path(), name) in used:
            return row, "duplicate", name
        used.add((parent.path(), name))
        other = parent.node(name)
        if other is not None and other.path() not in renamed:
            return row, "exists", name
    return None


def rename(nodes, names):
    """名前を変え、変えた数を返す。途中で失敗したら、元の名前に戻す。"""
    changes = [(node, node.name(), name) for node, name in zip(nodes, names)
               if node.name() != name]
    paths = {node.path() for node, _, _ in changes}

    def set_names(pairs):
        # 名前の入れ替えでぶつかるときだけ、いったん仮の名前にする
        if any(node.parent().node(name) is not None for node, name in pairs):
            for node, _ in pairs:
                node.setName("ssetk_renaming", unique_name=True)
        for node, name in pairs:
            node.setName(name)

    if not paths:
        return 0
    with hou.undos.group(TITLE):
        try:
            set_names([(node, new) for node, _, new in changes])
        except hou.Error:
            set_names([(node, old) for node, old, _ in changes if node.name() != old])
            raise
    return len(changes)


# ----------------------------------------------------------------------
# 言語の設定
# ----------------------------------------------------------------------
def _settings_path():
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"), "ssetk_renamer.json")


def load_language():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            language = json.load(f)["language"]
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    return LANGUAGES.index(language) if language in LANGUAGES else 0


def save_language(index):
    try:
        with open(_settings_path(), "w", encoding="utf-8") as f:
            json.dump({"language": LANGUAGES[index]}, f)
    except OSError:
        pass        # 保存できなくても、今の画面は切り替わる


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
class RenameWindow(style.Window):
    def __init__(self, parent=None):
        super(RenameWindow, self).__init__(TITLE, 460, 860, parent)
        self.language = load_language()
        self.original_nodes = list(hou.selectedNodes())
        self._texts = []        # (文字を入れる関数, TEXTの名前)
        self._labels = []       # 左の列。言語に合わせて幅をそろえる
        self._grids = []
        self._message = None    # 下に出す文 (TEXTの名前, 値, 警告か)

        self.language_group, languages = style.segments(
            LANGUAGE_LABELS, self.language, self.set_language, "language")
        title = self._text(style.label(), "title")
        head = style.row(title)
        head.addLayout(languages)
        self.body.addLayout(head)

        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(QtCore.Qt.NoFocus)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(style.px(22))
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setDefaultAlignment(
            QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        self.table.setMinimumHeight(style.px(110))
        self.body.addWidget(self.table, 1)

        line, spin = QtWidgets.QLineEdit, self._spin
        self.prefix, self.suffix, self.search, self.replace = line(), line(), line(), line()
        self.index_prefix, self.index_suffix = line(), line()
        self.spin_rm_pre, self.spin_rm_suf = spin(0), spin(0)
        self.start_index, self.padding = spin(1, 999999), spin(3)
        self.regex = self._text(QtWidgets.QCheckBox(), "regex")
        self.use_index = self._text(QtWidgets.QCheckBox(), "use_index")
        self.case = self._combo(*["case_" + case for case in CASES])
        self.index_type = self._combo("type_number", "type_lower", "type_upper")
        self.index_order = self._combo("order_selection", "order_left", "order_name")
        self.trailing_group, trailing = style.segments(
            ("", "", ""), 0, lambda *_: self.update_preview())
        for i, key in enumerate(("trailing_none", "trailing_digits", "trailing_optional")):
            self._text(self.trailing_group.button(i), key)
        self.separator_group, separators = style.segments(
            SEPARATORS, 0, lambda *_: self.update_preview())
        self._text(self.separator_group.button(0), "separator_none")
        note = self._text(style.label("", "hint"), "trailing_note")
        note.setWordWrap(True)

        self.form = style.FormArea()
        self._card(("prefix", self.prefix), ("remove_first", self.spin_rm_pre),
                   ("suffix", self.suffix), ("remove_last", self.spin_rm_suf))
        self._card(("search", self.search), ("replace", self.replace), (None, self.regex),
                   ("trailing", trailing), (None, note))
        self._card(("case", self.case))
        self._card((None, self.use_index), ("index_type", self.index_type),
                   ("order", self.index_order), ("start", self.start_index),
                   ("padding", self.padding), ("index_prefix", self.index_prefix),
                   ("index_suffix", self.index_suffix), ("separator", separators))

        self.body.addWidget(self.form)

        self.status = style.label("")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self.apply_btn = self._text(style.button("", self.apply, "primary"), "apply")
        self.body.addWidget(self.apply_btn)

        for widget in (self.prefix, self.suffix, self.search, self.replace,
                       self.index_prefix, self.index_suffix):
            widget.textChanged.connect(self.update_preview)
        for widget in (self.regex, self.use_index):
            widget.toggled.connect(self.update_preview)
        for widget in (self.case, self.index_type, self.index_order):
            widget.currentIndexChanged.connect(self.update_preview)
        for widget in (self.start_index, self.padding, self.spin_rm_pre, self.spin_rm_suf):
            widget.valueChanged.connect(self.update_preview)
        self.retranslate()
        # 低い画面でも、適用ボタンが画面の外に出ないようにする
        screen = QtWidgets.QApplication.desktop().availableGeometry(self.parentWidget() or self)
        self.resize(self.width(), min(self.height(), screen.height() - style.px(50)))

    # -- 部品 ----------------------------------------------------------
    def _text(self, widget, key):
        self._texts.append((widget.setText, key))
        return widget

    @staticmethod
    def _spin(value, high=99):
        widget = QtWidgets.QSpinBox()
        widget.setRange(0, high)
        widget.setValue(value)
        return widget

    def _combo(self, *keys):
        widget = QtWidgets.QComboBox()
        for i, key in enumerate(keys):
            widget.addItem("")
            self._texts.append((lambda text, i=i: widget.setItemText(i, text), key))
        return widget

    def _card(self, *rows):
        """まとまりごとの枠。左に項目名、右に入力欄を並べる。"""
        card = QtWidgets.QFrame()
        card.setObjectName("card")
        grid = QtWidgets.QGridLayout(card)
        grid.setContentsMargins(style.px(10), style.px(6), style.px(10), style.px(6))
        grid.setHorizontalSpacing(style.px(8))
        grid.setVerticalSpacing(style.px(4))
        grid.setColumnStretch(1, 1)
        for i, (key, field) in enumerate(rows):
            if key:
                label = self._text(style.label(), key)
                self._labels.append(label)
                grid.addWidget(label, i, 0)
            add = grid.addLayout if isinstance(field, QtWidgets.QLayout) else grid.addWidget
            # 「連番を付ける」は、今までどおり左の列に置く
            add(field, i, 0 if field is self.use_index else 1)
        self._grids.append(grid)
        self.form.body.addWidget(card)

    # -- 言語 ----------------------------------------------------------
    def tr_text(self, key, value=None):
        text = TEXT[key][self.language]
        return text if value is None else text.format(value)

    def set_language(self, index):
        self.language = index
        save_language(index)
        self.retranslate()

    def retranslate(self):
        for set_text, key in self._texts:
            set_text(self.tr_text(key))
        self.table.setHorizontalHeaderLabels([self.tr_text("original"), self.tr_text("preview")])
        width = max(label.sizeHint().width() for label in self._labels)
        for grid in self._grids:
            grid.setColumnMinimumWidth(0, width)
        self.form.updateGeometry()
        message = self._message
        self.update_preview()
        if message and not message[2]:      # 「変更しました」は、切り替えても残す
            self._show_message(*message)

    # -- 設定 ----------------------------------------------------------
    def sorted_nodes(self):
        nodes = []
        for node in self.original_nodes:
            try:
                node.name()
                nodes.append(node)
            except hou.ObjectWasDeleted:
                continue
        order = self.index_order.currentIndex()
        if order == 1:
            nodes.sort(key=lambda n: n.position()[0])
        elif order == 2:
            nodes.sort(key=lambda n: n.name().lower())
        return nodes

    def settings(self):
        return {
            "prefix": self.prefix.text(),
            "suffix": self.suffix.text(),
            "remove_prefix_count": self.spin_rm_pre.value(),
            "remove_suffix_count": self.spin_rm_suf.value(),
            "search": self.search.text(),
            "replace": self.replace.text(),
            "use_regex": self.regex.isChecked(),
            "trailing_mode": self.trailing_group.checkedId(),
            "case": CASES[self.case.currentIndex()],
            "use_index": self.use_index.isChecked(),
            "index_type": INDEX_TYPES[self.index_type.currentIndex()],
            "start_index": self.start_index.value(),
            "padding": self.padding.value(),
            "index_prefix": self.index_prefix.text(),
            "index_suffix": self.index_suffix.text(),
            "index_sep": SEPARATORS[self.separator_group.checkedId()],
        }

    # -- プレビューと適用 ----------------------------------------------
    def _show_message(self, key, value=None, warning=True):
        self._message = (key, value, warning) if key else None
        self.status.setObjectName("warning" if warning else "accent")
        self.status.style().unpolish(self.status)       # 色を付け直す
        self.status.style().polish(self.status)
        self.status.setText(self.tr_text(key, value) if key else "")
        self.status.setVisible(bool(key))

    def update_preview(self, *_):
        """(ノード, 新しい名前) を返す。適用できないときは None。"""
        is_number = self.index_type.currentIndex() == 0
        self.start_index.setEnabled(is_number)
        self.padding.setEnabled(is_number)

        nodes = self.sorted_nodes()
        names = [node.name() for node in nodes]
        try:
            results = build_names(names, self.settings())
            problem = find_problem(nodes, results) if nodes else (-1, "no_nodes", None)
        except (re.error, IndexError) as e:
            results, problem = names, (-1, "bad_regex", e)

        self.table.setRowCount(len(nodes))
        for row, (old, new) in enumerate(zip(names, results)):
            for column, text in enumerate((old, new)):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(row, column, item)
            if problem and row == problem[0]:
                item.setForeground(QtGui.QColor(style.WARNING))
            elif old != new:
                item.setForeground(QtGui.QColor(style.ACCENT))
        self._show_message(*(problem[1:] if problem else (None,)))
        self.apply_btn.setEnabled(problem is None)
        return None if problem else (nodes, results)

    def apply(self):
        # 画面を開いたあとでノードが変わっていることがあるので、計算し直す
        ready = self.update_preview()
        if ready is None:
            return
        try:
            count = rename(*ready)
        except hou.Error as e:
            self.update_preview()
            self._show_message("failed", e.instanceMessage())
            return
        self.update_preview()
        self._show_message("done", count, False)


def run():
    if not hou.selectedNodes():
        common.message(TEXT["no_selection"][load_language()], TITLE)
        return None
    return common.show_window(RenameWindow)
