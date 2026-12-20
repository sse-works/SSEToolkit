# -*- coding: utf-8 -*-
"""
ランチャーのツールにHotkeysを割り当てる。

設定は、Houdiniの設定フォルダの ssetk_hotkeys.json に保存する。Houdiniのキーで
動かせるのはシェルフツールだけなので、割り当てたツールの分だけ、同じフォルダの
toolbar/ssetk_hotkeys.shelf に「呼び出すだけのツール」を作る。

領域への割り当てはHoudini側には保存されないため、起動のたびに startup() で付け直す。

同じツールのシェルフにHoudiniのHotkeyが付いていれば、それも読み取って一緒に扱う。
変更したときだけ、シェルフ側を外して、こちらの設定に置き換える。
"""
import json
import os
import re
import shutil
import zlib

import hou
from hutil.Qt import QtCore, QtWidgets

from ssetk import tools as tool_list

FORMAT = "ssetk-hotkeys"
PREFIX = "ssetk_"
TITLE = "SSE Toolkit"

# (保存名, 表示名, Houdiniの領域)
AREAS = [
    ("all", "Houdini全体", "h"),
    ("network", "ネットワークエディタ", "h.pane.wsheet"),
    ("viewport", "ビューポート", "h.pane.gview"),
    ("parm", "パラメータ", "h.pane.parms"),
    ("anim", "アニメーションエディタ", "h.pane.chedit"),
]
AREA_LABELS = {area: label for area, label, _ in AREAS}
CONTEXTS = {area: context for area, _, context in AREAS}

_entries = None     # [{"tool": 表示名, "area": 保存名, "key": キー}, ...]
_active = set()     # Houdiniがキーで呼べるようになったツール
_bound = []         # 今Houdiniに割り当てているもの (領域, シンボル, キー)
_index = None
_dialog = None
_list_dialog = None
_shelf_names = None     # {シェルフツール名: ランチャーの表示名}
_shelf_cache = (None, [])


# ----------------------------------------------------------------------
# 保存、書き出し、読み込み
# ----------------------------------------------------------------------
def _pref(*names):
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"), *names)


def _write(path, entries):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": FORMAT, "version": 1, "hotkeys": entries}, f,
                  indent=2, ensure_ascii=False)


def normalize(key):
    """Houdiniの書き方にそろえる。使えないキーなら None。"""
    code = hou.hotkeys.stringToKeycode(key)
    return hou.hotkeys.keycodeToString(code) if code else None


def _read(path):
    """(使える設定, 読めなかった数) を返す。ファイルの形が違えば ValueError。"""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("format") != FORMAT \
            or not isinstance(data.get("hotkeys"), list):
        raise ValueError("SSE ToolkitのHotkeys設定ではありません。")
    entries, skipped = [], 0
    for item in data["hotkeys"]:
        item = item if isinstance(item, dict) else {}
        tool, area, key = item.get("tool"), item.get("area"), item.get("key")
        key = normalize(key) if isinstance(key, str) else None
        if isinstance(tool, str) and area in CONTEXTS and key:
            entries = _put(entries, tool, area, key)
        else:
            skipped += 1
    return entries, skipped


def _put(entries, tool, area, key):
    """1つの領域で、1つのツールに1つのキー、1つのキーに1つのツールを保つ。"""
    entries = [e for e in entries if e["area"] != area
               or (e["tool"] != tool and e["key"] != key)]
    if key:
        entries.append({"tool": tool, "area": area, "key": key})
    return entries


def entries():
    global _entries
    if _entries is None:
        path = _pref("ssetk_hotkeys.json")
        try:
            _entries = _read(path)[0] if os.path.exists(path) else []
        except (OSError, ValueError) as e:
            print("SSE Toolkit: {} を読み込めませんでした。{}".format(path, e))
            shutil.copyfile(path, path + ".bak")        # 次の保存で消さないように残す
            _entries = []
    return _entries


def _find_shelf_tools():
    """ランチャーのツールと同じものを、シェルフから探す。"""
    global _shelf_names
    if _shelf_names is None:
        labels, modules = {}, {}
        for tool in tool_list.TOOLS:
            labels[tool.label.strip().lower()] = tool.label
            modules.setdefault(tool.target.split(".")[0], tool.label)
        _shelf_names = {}
        for name, shelf_tool in hou.shelves.tools().items():
            if not name.startswith(PREFIX):
                label = labels.get(shelf_tool.label().strip().lower()) or modules.get(name)
                if label:
                    _shelf_names[name] = label
    return _shelf_names


def shelf_entries():
    """シェルフに付いているHoudiniのHotkey。"""
    global _shelf_cache
    index = hou.hotkeys.changeIndex()
    if _shelf_cache[0] != index:
        found = []
        for name, label in _find_shelf_tools().items():
            for area, _, context in AREAS:
                symbol = "{}.tool:{}".format(context, name)
                for key in hou.hotkeys.assignments(context, symbol):
                    found.append({"tool": label, "area": area, "key": key, "shelf": name})
        _shelf_cache = (index, found)
    return _shelf_cache[1]


def _identity(entry):
    return entry["tool"], entry["area"], entry["key"]


def all_entries():
    """この画面で付けたものと、シェルフに付いているものを合わせた全体。"""
    own = entries()
    known = {_identity(e) for e in own}
    return own + [e for e in shelf_entries() if _identity(e) not in known]


def shortcuts(tool):
    """[(領域の表示名, キー), ...]"""
    return [(AREA_LABELS[e["area"]], e["key"]) for e in all_entries()
            if e["tool"] == tool.label]


# ----------------------------------------------------------------------
# Houdiniへの割り当て
# ----------------------------------------------------------------------
def _tool_name(label):
    return "{}{}_{:08x}".format(PREFIX, re.sub(r"\W+", "_", label, flags=re.ASCII).strip("_"),
                                zlib.crc32(label.encode("utf-8")))


def _symbol(label, area):
    # ネットワークエディタだけは専用の名前を使う。全体用の名前を割り当てると、
    # ビューポートやパラメータの上でも反応してしまう。
    owner = CONTEXTS["network"] if area == "network" else "h"
    return "{}.tool:{}".format(owner, _tool_name(label))


def _make_shelf_tool(label):
    name = _tool_name(label)
    if hou.shelves.tool(name) is None:
        os.makedirs(_pref("toolbar"), exist_ok=True)
        hou.shelves.newTool(
            file_path=_pref("toolbar", "ssetk_hotkeys.shelf").replace("\\", "/"),
            name=name, label=label,
            script="from ssetk import hotkeys\nhotkeys.run({!r})".format(label))


def _backup_overrides():
    """Houdini自身のHotkey設定を、初回だけ控えておく。"""
    path = _pref(hou.hotkeys.currentKeymap() + ".keymap2.overrides")
    if os.path.exists(path) and not os.path.exists(path + ".ssetk_backup"):
        shutil.copyfile(path, path + ".ssetk_backup")


def _unbind():
    global _bound
    for context, symbol, key in _bound:
        hou.hotkeys.removeAssignment(context, symbol, key)
    _bound = []


def _save_overrides():
    _backup_overrides()
    if not hou.hotkeys.saveOverrides():
        raise RuntimeError("HoudiniのHotkey設定を保存できませんでした。")


def _bind(starting=False):
    """entries() のとおりに割り当て直す。"""
    global _index
    keys = hou.hotkeys
    _unbind()
    labels = {tool.label for tool in tool_list.TOOLS}
    used = [e for e in entries() if e["tool"] in labels]
    new = {e["tool"] for e in used} - _active
    if new:
        for label in sorted(new):
            _make_shelf_tool(label)
            for area in ("all", "network"):
                keys.addCommand(_symbol(label, area), label, "SSE Toolkit", ())
        # 読み直すと、新しいツールがキーで動くようになる。
        # 保存していないHotkeyの変更が消えないよう、先に保存する。
        if not starting:
            _save_overrides()
        keys.loadKeymap(keys.currentKeymap())
        _active.update(new)
    for e in used:
        binding = (CONTEXTS[e["area"]], _symbol(e["tool"], e["area"]), e["key"])
        if e["key"] in keys.assignments(binding[0], binding[1]) or keys.addAssignment(*binding):
            _bound.append(binding)
    _index = keys.changeIndex()


def startup():
    """Houdiniの起動時に呼ぶ。"""
    for name in hou.shelves.tools():
        if name.startswith(PREFIX):     # Houdini側に保存された古い割り当てを外す
            for context in ("h", CONTEXTS["network"]):
                hou.hotkeys.clearAssignments(context, "{}.tool:{}".format(context, name))
    if entries():
        _bind(starting=True)


def refresh():
    """HoudiniのHotkey画面などで割り当てが外れていたら付け直す。"""
    if _bound and hou.hotkeys.changeIndex() != _index:
        _bind()


def save(wanted):
    """全体を wanted のとおりにする。変わらないシェルフのHotkeyには触れない。"""
    global _entries
    wanted_ids = {_identity(e) for e in wanted}
    dropped = [e for e in shelf_entries() if _identity(e) not in wanted_ids]
    kept = {_identity(e) for e in shelf_entries()} & wanted_ids
    own = [dict(zip(("tool", "area", "key"), _identity(e)))
           for e in wanted if _identity(e) not in kept]
    _write(_pref("ssetk_hotkeys.json"), own)
    _entries = own
    if dropped:
        _unbind()
        for e in dropped:
            context = CONTEXTS[e["area"]]
            hou.hotkeys.removeAssignment(
                context, "{}.tool:{}".format(context, e["shelf"]), e["key"])
        _save_overrides()
    _bind()
    if _list_dialog and _list_dialog.isVisible():
        _list_dialog.refresh()


def run(label):
    """シェルフツールから呼ばれる。"""
    from ssetk import launcher
    for tool in tool_list.TOOLS:
        if tool.label == label:
            launcher.execute(tool)
            return
    hou.ui.setStatusMessage("SSE Toolkit: {} が見つかりません。".format(label),
                            hou.severityType.Warning)


def conflicts(tool, area, key):
    """同じキーを使っているものを説明する。なければ空文字。"""
    lines = ["「{}」から、このツールへ移します。".format(e["tool"]) for e in all_entries()
             if e["area"] == area and e["key"] == key and e["tool"] != tool.label]
    context, symbol = CONTEXTS[area], _symbol(tool.label, area)
    same, wider, narrower = [], [], 0
    for conflict in hou.hotkeys.findConflicts(context, symbol, key):
        where, command = conflict.split("?", 1)
        name = command.rsplit(":", 1)[-1]
        if ".tool:" + PREFIX in command or (
                ".tool:" in command and name in _find_shelf_tools()
                and (where == context or _find_shelf_tools()[name] == tool.label)):
            continue
        label = hou.hotkeys.hotkeyLabel(command) or command.rsplit(":", 1)[-1]
        if where == context:
            same.append(label)
        elif context.startswith(where + "."):
            wider.append(label)
        else:
            narrower += 1
    if same:
        lines.append("同じ領域で「{}」も使っています。別のキーをおすすめします。".format(
            "」「".join(same[:3])))
    if wider:
        lines.append("この領域では「{}」の代わりに、このツールが動きます。".format(
            "」「".join(wider[:3])))
    if narrower:
        lines.append("場所によっては、Houdiniの操作（{}件）が優先されます。".format(narrower))
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 設定画面
# ----------------------------------------------------------------------
class KeyField(QtWidgets.QLineEdit):
    """押したキーをそのまま記録する欄。"""
    changed = QtCore.Signal()

    def __init__(self, key=""):
        super(KeyField, self).__init__(key)
        self.setReadOnly(True)
        self.setPlaceholderText("クリックしてキーを押す")

    def event(self, event):
        # Houdiniや画面のキー操作より先に受け取る
        if event.type() == QtCore.QEvent.ShortcutOverride:
            event.accept()
            return True
        if event.type() == QtCore.QEvent.KeyPress and self._record(event):
            return True
        return super(KeyField, self).event(event)

    def _record(self, event):
        plain = event.modifiers() in (QtCore.Qt.NoModifier, QtCore.Qt.ShiftModifier)
        if plain and event.key() in (
                QtCore.Qt.Key_Escape, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter,
                QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab):
            return False        # 画面の操作に使う
        if event.key() in (QtCore.Qt.Key_Control, QtCore.Qt.Key_Shift, QtCore.Qt.Key_Alt,
                           QtCore.Qt.Key_Meta, QtCore.Qt.Key_unknown):
            return True
        text = hou.qt.qtKeyToString(event.key(), int(event.modifiers()), event.text())
        key = normalize(text) if text else None
        if key:
            self.setText(key)
            self.changed.emit()
        return True


class HotkeyDialog(QtWidgets.QDialog):
    def __init__(self, tool, parent=None):
        super(HotkeyDialog, self).__init__(parent)
        self.tool = tool
        self.setWindowTitle("Hotkeys: {}".format(tool.label))
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        self.current = {}
        for e in all_entries():
            if e["tool"] == tool.label:
                self.current.setdefault(e["area"], e["key"])
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel("働かせたい領域の欄をクリックして、キーを押してください。"))
        grid = QtWidgets.QGridLayout()
        layout.addLayout(grid)
        self.fields = {}
        for row, (area, label, _context) in enumerate(AREAS):
            field = self.fields[area] = KeyField(self.current.get(area, ""))
            field.changed.connect(self._check)
            clear = QtWidgets.QPushButton("消す")
            clear.setAutoDefault(False)
            clear.setFocusPolicy(QtCore.Qt.NoFocus)
            clear.clicked.connect(lambda _=False, f=field: (f.clear(), self._check()))
            grid.addWidget(QtWidgets.QLabel(label), row, 0)
            grid.addWidget(field, row, 1)
            grid.addWidget(clear, row, 2)
        self.message = QtWidgets.QLabel()
        self.message.setWordWrap(True)
        self.message.setAlignment(QtCore.Qt.AlignTop)
        self.message.setMinimumSize(hou.ui.scaledSize(400), hou.ui.scaledSize(90))
        layout.addWidget(self.message, 1)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._check()

    def _check(self):
        lines = []
        for area, field in self.fields.items():
            text = conflicts(self.tool, area, field.text()) if field.text() else ""
            if text:
                lines.append("{} {}: {}".format(AREA_LABELS[area], field.text(), text))
        self.message.setText("\n".join(lines))

    def accept(self):
        new = all_entries()
        for area, field in self.fields.items():
            if field.text() == self.current.get(area, ""):
                continue
            new = _put(new, self.tool.label, area, field.text())
        try:
            save(new)
        except (OSError, RuntimeError, hou.Error) as e:
            hou.ui.displayMessage("Hotkeysを保存できませんでした。\n{}".format(e),
                                  severity=hou.severityType.Error, title=TITLE)
            return
        super(HotkeyDialog, self).accept()


class ListDialog(QtWidgets.QDialog):
    """設定済みのHotkeysを、全体で1つの一覧にする。"""

    def __init__(self, parent=None):
        super(ListDialog, self).__init__(parent)
        self.setWindowTitle("Hotkeys一覧")
        self.resize(hou.ui.scaledSize(620), hou.ui.scaledSize(420))
        self.count = QtWidgets.QLabel()
        self.table = QtWidgets.QTreeWidget()
        self.table.setHeaderLabels(["ツール", "領域", "キー", "設定した場所"])
        self.table.setRootIsDecorated(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, QtCore.Qt.AscendingOrder)
        self.table.itemDoubleClicked.connect(lambda *_: self.edit_selected())
        self.table.itemSelectionChanged.connect(self._update_button)
        self.change = QtWidgets.QPushButton("変更…")
        self.change.clicked.connect(self.edit_selected)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.change)
        row.addStretch(1)
        for text, function in (("書き出す…", export_file), ("読み込む…", import_file),
                               ("閉じる", self.close)):
            button = QtWidgets.QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, f=function: f())
            row.addWidget(button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.count)
        layout.addWidget(self.table, 1)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        self.table.clear()
        self.tools = {tool.label: tool for tool in tool_list.TOOLS}
        found = all_entries()
        for e in found:
            place = "シェルフ (Houdini)" if "shelf" in e else "この画面"
            if e["tool"] not in self.tools:
                place = "ツールが見つかりません"
            self.table.addTopLevelItem(QtWidgets.QTreeWidgetItem(
                [e["tool"], AREA_LABELS[e["area"]], e["key"], place]))
        for column in range(4):
            self.table.resizeColumnToContents(column)
        self.count.setText("{}件。新しく付けるときは、ランチャーでツールを右クリックします。".format(
            len(found)))
        self._update_button()

    def _selected(self):
        items = self.table.selectedItems()
        return self.tools.get(items[0].text(0)) if items else None

    def _update_button(self):
        self.change.setEnabled(self._selected() is not None)

    def edit_selected(self):
        if self._selected():
            edit(self._selected(), self)


def show_list():
    global _list_dialog
    _list_dialog = ListDialog(hou.qt.mainWindow())
    _list_dialog.show()


def edit(tool, parent=None):
    global _dialog
    _dialog = HotkeyDialog(tool, parent or hou.qt.mainWindow())
    _dialog.show()
    _dialog.fields["network"].setFocus()


def export_file():
    if not all_entries():
        hou.ui.displayMessage("Hotkeysがまだ1つもありません。", title=TITLE)
        return
    path = hou.ui.selectFile(title="Hotkeysを書き出す", pattern="*.json",
                             start_directory="$HOME/", default_value="ssetk_hotkeys.json",
                             chooser_mode=hou.fileChooserMode.Write)
    if not path:
        return
    path = hou.text.expandString(path)
    if not path.lower().endswith(".json"):
        path += ".json"
    try:
        _write(path, [dict(zip(("tool", "area", "key"), _identity(e)))
                      for e in all_entries()])
    except OSError as e:
        hou.ui.displayMessage("書き出せませんでした。\n{}".format(e),
                              severity=hou.severityType.Error, title=TITLE)
        return
    hou.ui.setStatusMessage("SSE Toolkit: {}件を書き出しました。{}".format(len(all_entries()), path))


def import_file():
    path = hou.ui.selectFile(title="Hotkeysを読み込む", pattern="*.json",
                             chooser_mode=hou.fileChooserMode.Read)
    if not path:
        return
    try:
        loaded, skipped = _read(hou.text.expandString(path))
    except (OSError, ValueError) as e:
        hou.ui.displayMessage("読み込めませんでした。\n{}".format(e),
                              severity=hou.severityType.Error, title=TITLE)
        return
    labels = {tool.label for tool in tool_list.TOOLS}
    missing = sorted({e["tool"] for e in loaded} - labels)
    text = "{}件のHotkeysを読み込みます。".format(len(loaded))
    if missing:
        text += "\n\n次のツールは今ありません。設定は残し、ツールを入れると有効になります。\n" \
            + "\n".join(missing)
    if skipped:
        text += "\n\n{}件は、キーか領域を読めないため飛ばします。".format(skipped)
    choice = hou.ui.displayMessage(
        text, buttons=("今の設定に足す", "すべて置き換える", "やめる"),
        default_choice=0, close_choice=2, title=TITLE)
    if choice == 2:
        return
    new = [] if choice == 1 else all_entries()
    for e in loaded:
        if _identity(e) in {_identity(n) for n in new}:
            continue
        new = _put(new, e["tool"], e["area"], e["key"])
    try:
        save(new)
    except (OSError, RuntimeError, hou.Error) as e:
        hou.ui.displayMessage("保存できませんでした。\n{}".format(e),
                              severity=hou.severityType.Error, title=TITLE)