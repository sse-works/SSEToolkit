# -*- coding: utf-8 -*-
"""
Node Swapper

選択ノード、または同じタイプのノードを、一覧から選んだタイプに差し替える。
接続、位置、名前、コメント、フラグ、ネットワークボックスは引き継ぐ。
パラメータは、選んだときだけ、初期値から変えた同じ名前のものを引き継ぐ。
"""
import collections
import json
import os
import re

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, node_designer, style

TITLE = "Node Swapper"
MAX_RECENT = 8
NOTE = "Swapped from '"
RED = (1.0, 0.0, 0.0)

SELECTED, SAME_TYPE = range(2)
SCOPES = ("選択ノード", "同じタイプ")
STANDARD, KEEP, CUSTOM = range(3)
COLOR_MODES = ("標準", "元の色", "指定")
COLUMNS = 10

FLAGS = (hou.nodeFlag.Display, hou.nodeFlag.Render, hou.nodeFlag.Template, hou.nodeFlag.Bypass)
MULTIPARMS = (hou.folderType.MultiparmBlock, hou.folderType.ScrollingMultiparmBlock,
              hou.folderType.TabbedMultiparmBlock)
NOT_VALUES = (hou.parmTemplateType.Button, hou.parmTemplateType.Label,
              hou.parmTemplateType.Separator, hou.parmTemplateType.FolderSet)

# nodes: 差し替えるノード、problem: 差し替えられない理由、warnings: 失われるもの
Plan = collections.namedtuple("Plan", "nodes problem warnings")


# ----------------------------------------------------------------------
# ノードタイプ
# ----------------------------------------------------------------------
def _version(node_type):
    return tuple(int(n) for n in re.findall(r"\d+", node_type.nameComponents()[3]))


def available_types(category):
    """差し替え先に選べるタイプ。最新のバージョンだけにする。

    非表示と廃止のもの、特定のノードの中でしか作れないもの（scopeがあるもの）は除く。
    """
    latest = {}
    for node_type in category.nodeTypes().values():
        if node_type.hidden() or node_type.deprecated() or node_type.nameComponents()[0]:
            continue
        key = node_type.nameComponents()[1:3]
        if key not in latest or _version(latest[key]) < _version(node_type):
            latest[key] = node_type
    return sorted(latest.values(), key=lambda t: (t.description().lower(), t.name()))


def score(node_type, query):
    """小さいほど上位。一致しなければ None。"""
    label = node_type.description().lower()
    name = node_type.nameComponents()[2].lower()
    words = label.split()
    if query in (label, name):
        return 0
    if label.startswith(query) or name.startswith(query):
        return 1
    if any(word.startswith(query) for word in words):
        return 2
    if "".join(word[0] for word in words).startswith(query):
        return 3
    if query in label or query in name:
        return 4
    text = "{} {}".format(label, node_type.name().lower())
    return 5 if all(part in text for part in query.split()) else None


def search(types, query):
    query = query.strip().lower()
    hits = [(score(t, query), bool(t.nameComponents()[1]), len(t.description()), i)
            for i, t in enumerate(types)]
    return [types[hit[-1]] for hit in sorted(h for h in hits if h[0] is not None)]


def _recent_path():
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"),
                        "ssetk_node_swapper.json")


def load_recent():
    """{カテゴリ名: [タイプ名, …]}"""
    try:
        with open(_recent_path(), encoding="utf-8") as f:
            data = json.load(f)["recent"]
        return {str(k): [str(name) for name in names] for k, names in data.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def add_recent(node_type):
    recent = load_recent()
    category, name = node_type.category().name(), node_type.name()
    names = [n for n in recent.get(category, []) if n != name]
    recent[category] = ([name] + names)[:MAX_RECENT]
    try:
        with open(_recent_path(), "w", encoding="utf-8") as f:
            json.dump({"recent": recent}, f, ensure_ascii=False, indent=2)
    except OSError:
        pass        # 保存できなくても、差し替えには影響しない


# ----------------------------------------------------------------------
# 差し替え
# ----------------------------------------------------------------------
def _has_contents(node):
    """中に、差し替えると消えるノードがあるか。"""
    if node.isLockedHDA():      # Solverなど、一部だけ編集できるHDA
        definition = node.type().definition()
        return definition is not None and "EditableNodes" in definition.sections()
    return bool(node.children())


def make_plan(nodes, new_type):
    """何が起きるかを、差し替える前に調べる。"""
    if not nodes:
        return Plan([], "ノードを選択してください", [])
    parent = nodes[0].parent()
    if parent.path() == "/":
        return Plan([], "この階層のノードは差し替えられません", [])
    if parent.isLockedHDA() or parent.isInsideLockedHDA():
        return Plan([], "ロックされたHDAの中は差し替えられません", [])
    if new_type is None:
        return Plan(nodes, "差し替え先を選んでください", [])
    nodes = [n for n in nodes if n.type() != new_type]
    if not nodes:
        return Plan([], "すでに同じタイプです", [])

    max_inputs, max_outputs = new_type.maxNumInputs(), new_type.maxNumOutputs()
    inputs = [c for n in nodes for c in n.inputConnections()]
    outputs = [c for n in nodes for c in n.outputConnections()]
    if outputs and max_outputs == 0:
        return Plan(nodes, "差し替え先に出力がないため、下流へつながっているノードは差し替えられません", [])
    warnings = []
    for count, text in (
            (sum(c.inputIndex() >= max_inputs for c in inputs),
             "入力が足りないため、上流との接続が{}本切れます"),
            (sum(c.outputIndex() >= max_outputs for c in outputs),
             "出力が足りないため、下流との接続{}本は最後の出力につなぎ直します"),
            (sum(_has_contents(n) for n in nodes), "{}個は、中のノードが消えます"),
            (sum(bool(n.spareParms()) for n in nodes),
             "{}個は、自分で追加したパラメータが消えます")):
        if count:
            warnings.append(text.format(count))
    return Plan(nodes, "", warnings)


def _copy_parm(source, target):
    """値、エクスプレッション、キーをコピーする。コピーできたら True。"""
    kind, other = source.parmTemplate(), target.parmTemplate()
    if kind.type() != other.type() or len(source) != len(target) or kind.type() in NOT_VALUES:
        return False
    if kind.type() == hou.parmTemplateType.Folder:
        if kind.folderType() not in MULTIPARMS or other.folderType() not in MULTIPARMS:
            return False
    if kind.type() == hou.parmTemplateType.Menu and source[0].menuItems() != target[0].menuItems():
        # 同じ番号でも意味が違うので、項目の名前で合わせる
        token = source[0].evalAsString()
        if source[0].keyframes() or token not in target[0].menuItems():
            return False
        target[0].set(token)
        return True
    for a, b in zip(source, target):
        b.setFromParm(a)
    return True


def copy_parms(old, new):
    """初期値から変えた、同じ名前のパラメータを引き継ぐ。引き継いだ数を返す。"""
    count = 0
    for source in old.parmTuples():     # マルチパラメータは、個数、中身の順に並んでいる
        target = new.parmTuple(source.name())
        if target is None or source.isAtDefault(False, True):
            continue
        try:
            count += _copy_parm(source, target)
        except (hou.Error, TypeError):      # ロックされているなど
            continue
    return count


def _copy_flags(old, new):
    for flag in FLAGS:
        try:
            on = old.isGenericFlagSet(flag)
            # OBJ以外の表示フラグは、ネットワークに1つなので、オフは写さない
            if on or isinstance(old, hou.ObjNode):
                new.setGenericFlag(flag, on)
        except hou.Error:       # そのフラグがないタイプ
            continue


def _comment(old, note):
    lines = old.comment().splitlines()
    if note:
        lines = [line for line in lines if not line.startswith(NOTE)]
        lines.append("{}{}'".format(NOTE, old.type().name()))
    return "\n".join(lines)


def _swap_one(old, new_type, color, note, parms):
    inputs = [(c.inputIndex(), c.inputItem(), c.inputItemOutputIndex())
              for c in old.inputConnections()]
    outputs = [(c.outputItem(), c.inputIndex(), c.outputIndex())
               for c in old.outputConnections()]
    new = old.parent().createNode(new_type.name(), exact_type_name=True)
    new.setPosition(old.position())
    for index, source, source_output in inputs:
        if index < new_type.maxNumInputs():
            new.setInput(index, source, source_output)
    for target, index, output in outputs:
        target.setInput(index, new, min(output, new_type.maxNumOutputs() - 1))
    copied = copy_parms(old, new) if parms else 0
    _copy_flags(old, new)
    comment = _comment(old, note)
    if comment:
        new.setComment(comment)
        new.setGenericFlag(hou.nodeFlag.DisplayComment,
                           note or old.isGenericFlagSet(hou.nodeFlag.DisplayComment))
    if color == KEEP:
        new.setColor(old.color())
    elif color is not None:
        new.setColor(color)
    box = old.parentNetworkBox()
    if box is not None:
        box.addItem(new)
    name = old.name()
    old.destroy()
    new.setName(name, unique_name=True)
    return new, copied


def swap(nodes, new_type, color=None, note=True, parms=False):
    """nodesを差し替え、(新しいノードの一覧, 引き継いだパラメータの数) を返す。

    colorは None（タイプの標準の色）、KEEP（元の色）、hou.Color のどれか。
    途中でエラーになったら、全部を元に戻してから hou.Error を出す。
    """
    parent = nodes[0].parent()
    before = {n.sessionId() for n in parent.children()}
    created, copied = [], 0
    try:
        with hou.undos.group(TITLE):
            for old in nodes:
                new, count = _swap_one(old, new_type, color, note, parms)
                created.append(new)
                copied += count
            for i, new in enumerate(created):
                new.setSelected(True, clear_all_selected=(i == 0))
    except hou.Error:
        if {n.sessionId() for n in parent.children()} != before:
            hou.undos.performUndo()
        raise
    return created, copied


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
class TypeModel(QtCore.QAbstractListModel):
    """rowsは、ノードタイプと見出し（文字）の一覧。アイコンは表示するときに読む。"""

    def __init__(self, parent=None):
        super(TypeModel, self).__init__(parent)
        self.rows = []
        self._icons = {}

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, _parent=None):
        return len(self.rows)

    def flags(self, index):
        if index.isValid() and isinstance(self.rows[index.row()], str):
            return QtCore.Qt.NoItemFlags
        return QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable

    def data(self, index, role=QtCore.Qt.DisplayRole):
        if not index.isValid():
            return None
        entry = self.rows[index.row()]
        if isinstance(entry, str):
            return entry if role == QtCore.Qt.DisplayRole else None
        if role == QtCore.Qt.DisplayRole:
            return entry.description()
        if role == QtCore.Qt.ToolTipRole:
            return "{}\n{}".format(entry.description(), entry.name())
        if role == QtCore.Qt.UserRole:
            return entry.name()
        if role == QtCore.Qt.DecorationRole:
            return self.icon(entry.icon())
        return None

    def icon(self, name):
        if name not in self._icons:
            try:
                icon = hou.qt.Icon(name)
            except Exception:       # アイコンが見つからない
                icon = hou.qt.Icon("SOP_subnet")
            self._icons[name] = icon
        return self._icons[name]


class TypeDelegate(QtWidgets.QStyledItemDelegate):
    """右端に、内部名を薄く書く。"""

    def _name(self, option, index):
        return option.fontMetrics.elidedText(
            index.data(QtCore.Qt.UserRole) or "", QtCore.Qt.ElideMiddle, option.rect.width() // 2)

    def initStyleOption(self, option, index):
        super(TypeDelegate, self).initStyleOption(option, index)
        name = self._name(option, index)
        if name:
            used = option.fontMetrics.boundingRect(name).width() + style.px(48)
            option.text = option.fontMetrics.elidedText(
                option.text, QtCore.Qt.ElideRight, option.rect.width() - used)

    def paint(self, painter, option, index):
        super(TypeDelegate, self).paint(painter, option, index)
        name = self._name(option, index)
        if name:
            painter.save()
            painter.setPen(QtGui.QColor("#8A8A8A"))
            painter.drawText(option.rect.adjusted(0, 0, -style.px(8), 0),
                             int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter), name)
            painter.restore()


class NodeSwapper(style.Window):
    def __init__(self, parent=None):
        super(NodeSwapper, self).__init__(TITLE, 400, 620, parent)
        self.scope = SAME_TYPE
        self.color_mode = STANDARD
        self.color = QtGui.QColor.fromRgbF(*RED)
        self.category = None
        self.types = []
        self.new_type = None
        self.plan = Plan([], "", [])
        self.last_swap = None        # (差し替え先, できたノードのid, 見出し, 結果の文)
        self._following = False

        # 対象
        self.scope_group = QtWidgets.QButtonGroup(self)
        chips = []
        for i, text in enumerate(SCOPES):
            chip = style.button(text, lambda i=i: self.set_scope(i), "chip")
            chip.setCheckable(True)
            chip.setChecked(i == self.scope)
            self.scope_group.addButton(chip, i)
            chips.append(chip)
        self.body.addLayout(style.row(*chips))
        self.heading = style.ElidedLabel("", "strong")
        self.body.addWidget(self.heading)

        # 差し替え先
        self.body.addWidget(style.label("差し替え先", "caption"))
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("検索…（名前、頭文字）")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self.fill_types())
        self.search.returnPressed.connect(self.run)
        self.search.installEventFilter(self)
        self.body.addWidget(self.search)
        self.model = TypeModel(self)
        self.view = QtWidgets.QListView()
        self.view.setObjectName("types")
        self.view.setModel(self.model)
        self.view.setItemDelegate(TypeDelegate(self.view))
        self.view.setUniformItemSizes(True)
        self.view.setIconSize(QtCore.QSize(style.px(18), style.px(18)))
        self.view.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.view.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.view.setFocusPolicy(QtCore.Qt.NoFocus)         # 入力は常に検索欄へ
        self.view.setMinimumHeight(style.px(120))
        self.view.selectionModel().currentChanged.connect(self.on_type)
        self.body.addWidget(self.view, 1)

        # 色
        self.body.addWidget(style.label("色", "caption"))
        self.color_group, modes = style.segments(COLOR_MODES, STANDARD, self.set_color_mode)
        for i, tip in enumerate(("差し替え先のタイプの、最初の色", "元のノードの色を引き継ぐ",
                                 "下から選んだ色")):
            self.color_group.button(i).setToolTip(tip)
        self.body.addLayout(modes)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(style.px(4))
        self.swatches = []
        palette = [RED, node_designer.DEFAULT_COLOR] + [c for c, _ in node_designer.COLORS]
        for i, rgb in enumerate(palette):
            color = QtGui.QColor.fromRgbF(*rgb)
            swatch = style.swatch(color, lambda c=color: self.set_color(c), 22)
            swatch.setCheckable(True)
            grid.addWidget(swatch, i // COLUMNS, i % COLUMNS)
            self.swatches.append((swatch, color))
        self.body.addLayout(grid)
        self.other_color = style.button("ほかの色…", self.choose_color)
        self.body.addLayout(style.row(self.other_color))

        # 引き継ぎ
        self.body.addWidget(style.label("Options", "caption"))
        self.parms = QtWidgets.QCheckBox("変更した、同じ名前のパラメータを引き継ぐ")
        self.note = QtWidgets.QCheckBox("元のタイプをコメントに残す")
        self.note.setChecked(True)
        self.body.addWidget(self.parms)
        self.body.addWidget(self.note)

        self.warning = style.label("", "warning")
        self.warning.setWordWrap(True)
        self.body.addWidget(self.warning)
        self.status = style.label()
        self.status.setWordWrap(True)
        self.swap_button = style.button("Swap", self.run, "primary")
        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.swap_button)
        self.body.addLayout(foot)

        self.refresh_color()
        self.refresh()
        self.search.setFocus()

    # -- 選択ノードを追いかける ----------------------------------------
    def showEvent(self, event):
        super(NodeSwapper, self).showEvent(event)
        if not self._following:
            hou.ui.addSelectionCallback(self.follow)
            self._following = True

    def hideEvent(self, event):
        super(NodeSwapper, self).hideEvent(event)
        if self._following:
            hou.ui.removeSelectionCallback(self.follow)
            self._following = False

    def follow(self, selection):       # Houdiniが名前付きで渡すので、引数の名前は変えない
        self.refresh()

    def enterEvent(self, event):
        """接続などを変えて戻ってきたら、調べ直す。"""
        self.refresh()
        super(NodeSwapper, self).enterEvent(event)

    def eventFilter(self, obj, event):
        """検索欄の↑↓で、一覧を選ぶ。"""
        if obj is self.search and event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Up, QtCore.Qt.Key_Down,
                QtCore.Qt.Key_PageUp, QtCore.Qt.Key_PageDown):
            QtWidgets.QApplication.sendEvent(self.view, event)
            return True
        return super(NodeSwapper, self).eventFilter(obj, event)

    # -- 対象 ----------------------------------------------------------
    def targets(self):
        selected = hou.selectedNodes()
        if not selected:
            return []
        parent = selected[-1].parent()      # 最後に選んだノードのネットワーク
        nodes = [n for n in selected if n.parent() == parent]
        if self.scope == SELECTED:
            return nodes
        types = {n.type() for n in nodes}
        return [n for n in parent.children() if n.type() in types]

    def set_scope(self, scope):
        self.scope = scope
        self.last_swap = None
        self.refresh()

    def refresh(self):
        nodes = self.targets()
        category = nodes[0].type().category() if nodes else None
        if category is not None and category != self.category:
            self.category = category
            self.types = available_types(category)
            self.new_type = None
            self.fill_types()
        self.plan = make_plan(nodes, self.new_type)

        if self.last_swap and self.last_swap[0] == self.new_type and self.last_swap[1] == {
                n.sessionId() for n in hou.selectedNodes()}:
            heading, text, warnings = self.last_swap[2], self.last_swap[3], []
        else:
            self.last_swap = None
            heading = self.make_heading(self.plan.nodes or nodes)
            text = self.plan.problem or "{}個を差し替えます".format(len(self.plan.nodes))
            warnings = self.plan.warnings
        self.heading.set_full_text(heading)
        self.status.setText(text)
        self.warning.setText("\n".join("・" + line for line in warnings))
        self.warning.setVisible(bool(warnings))
        self.swap_button.setEnabled(not self.plan.problem)

    def make_heading(self, nodes):
        if not nodes:
            return ""
        names = sorted({n.type().name() for n in nodes})
        source = names[0] if len(names) == 1 else "{} ほか{}種類".format(names[0], len(names) - 1)
        return "{} → {}".format(source, self.new_type.name() if self.new_type else "")

    # -- 差し替え先 ----------------------------------------------------
    def fill_types(self):
        """検索の結果を並べる。検索が空なら、最近使ったものを上に出す。"""
        query = self.search.text().strip()
        chosen = self.new_type
        if query:
            rows = search(self.types, query)
            chosen = rows[0] if rows else None
        else:
            by_name = {t.name(): t for t in self.types}
            names = load_recent().get(self.category.name(), []) if self.category else []
            recent = [by_name[name] for name in names if name in by_name]
            rows = self.types
            if recent:
                rows = (["最近使ったもの"] + recent + ["すべて"]
                        + [t for t in self.types if t not in recent])
            if chosen is None:
                chosen = recent[0] if recent else by_name.get("null")
        self.model.set_rows(rows)
        self.new_type = None
        if chosen in rows:
            row = rows.index(chosen)
            self.view.setCurrentIndex(self.model.index(row))
            if row <= 1:
                self.view.scrollToTop()     # 見出しも見せる
        else:
            self.refresh()

    def on_type(self, index, _old=None):
        entry = self.model.rows[index.row()] if index.isValid() else None
        if isinstance(entry, hou.NodeType):
            self.new_type = entry
            self.refresh()

    # -- 色 ------------------------------------------------------------
    def set_color_mode(self, mode):
        self.color_mode = mode
        self.refresh_color()

    def set_color(self, color):
        self.color = color
        self.set_color_mode(CUSTOM)

    def choose_color(self):
        color = QtWidgets.QColorDialog.getColor(self.color, self)
        if color.isValid():
            self.set_color(color)

    def refresh_color(self):
        self.color_group.button(self.color_mode).setChecked(True)
        custom = self.color_mode == CUSTOM
        listed = False
        for swatch, color in self.swatches:
            match = custom and color.name() == self.color.name()
            swatch.setChecked(match)
            listed = listed or match
        # 見本にない色は、ボタンの左にその色を出す
        icon = QtGui.QIcon()
        if custom and not listed:
            pixmap = QtGui.QPixmap(style.px(14), style.px(14))
            pixmap.fill(self.color)
            icon = QtGui.QIcon(pixmap)
        self.other_color.setIcon(icon)

    def chosen_color(self):
        if self.color_mode == CUSTOM:
            return hou.Color(self.color.redF(), self.color.greenF(), self.color.blueF())
        return KEEP if self.color_mode == KEEP else None

    # -- 実行 ----------------------------------------------------------
    def run(self):
        before = self.plan
        self.refresh()
        if self.plan.problem:
            return
        if self.plan != before:     # 表示したあとで、ノードや接続が変わった
            self.status.setText("内容が変わったので、確認し直しました。よければもう一度押してください")
            return
        new_type, heading = self.new_type, self.make_heading(self.plan.nodes)
        try:
            created, copied = swap(self.plan.nodes, new_type, self.chosen_color(),
                                   self.note.isChecked(), self.parms.isChecked())
        except hou.Error as e:
            self.refresh()
            common.message("差し替えられなかったので、元に戻しました。\n\n{}".format(
                e.instanceMessage() or e), TITLE, error=True)
            return
        text = "{}個を差し替えました".format(len(created))
        if self.parms.isChecked():
            text += "（パラメータ{}個を引き継ぎ）".format(copied)
        self.last_swap = (new_type, {n.sessionId() for n in created}, heading, text)
        add_recent(new_type)
        self.refresh()


def show():
    return common.show_window(NodeSwapper)
