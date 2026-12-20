# -*- coding: utf-8 -*-
"""
SSE Toolkit ランチャー

ネットワークエディタで Shift+Tab を押すと、マウスの位置に開く小型ランチャー。
ツールの一覧は tools.py にある。「よく使う」はHoudiniの設定フォルダに保存する。

    文字入力      名前・説明・頭文字 (ao = Attribute Origin) で検索
    ↑ ↓ / Enter   選ぶ / 実行
    ← → / Tab     分類を切り替え (← → は検索が空のとき)
    右クリック    「よく使う」に追加 / 外す、Hotkeysの設定
    右上のボタン  Hotkeysの一覧、書き出し、読み込み
    Esc           閉じる (もう一度 Shift+Tab でも閉じる)
"""
import json
import os
import traceback

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import hotkeys, tools as tool_list

ROLE = QtCore.Qt.UserRole
MAX_FAVORITES = 11

STYLE = """
#ssetkLauncher { background: #2B2B2B; border: 1px solid #5A5A5A; }
#ssetkLauncher QLabel { color: #A8A8A8; background: transparent; }
#ssetkLauncher QLabel#title { color: #F0F0F0; font-weight: bold; }
#ssetkLauncher QWidget#footer { background: #232323; border-top: 1px solid #3C3C3C; }
#ssetkLauncher QLineEdit {
    background: #1F1F1F; border: 1px solid #444444; border-radius: 4px;
    color: #F0F0F0; padding: 4px 6px;
}
#ssetkLauncher QToolButton {
    background: transparent; border: 1px solid transparent; border-radius: 4px;
    color: #9A9A9A; padding: 3px;
}
#ssetkLauncher QToolButton:hover { background: #4A4033; border-color: #F2A33A; color: #FFFFFF; }
#ssetkLauncher QListWidget { background: transparent; border: none; outline: none; color: #DADADA; }
#ssetkLauncher QListWidget::item { padding: 3px 6px; border-radius: 3px; }
#ssetkLauncher QListWidget::item:selected { background: #4A4033; color: #FFFFFF; }
#ssetkLauncher QListWidget#categories { color: #A8A8A8; border-right: 1px solid #3C3C3C; }
#ssetkLauncher QListWidget#categories::item:selected { background: #3C3C3C; color: #FFFFFF; }
#ssetkLauncher QListWidget#categories::item:disabled { background: transparent; color: #666666; }
"""

_launcher = None
_icons = {}


def _px(value):
    return int(hou.ui.scaledSize(value))


def _icon(name):
    """アイコンは初めて表示するときに読み、以後は使い回す。"""
    if name not in _icons:
        try:
            if name.startswith("$"):
                _icons[name] = QtGui.QIcon(hou.text.expandString(name))
            else:
                _icons[name] = hou.qt.Icon(name)
        except Exception:
            _icons[name] = QtGui.QIcon()
        if _icons[name].pixmap(18, 18).isNull():        # アイコンが見つからないとき
            _icons[name] = hou.qt.Icon("SOP_subnet")
    return _icons[name]


# ----------------------------------------------------------------------
# 検索
# ----------------------------------------------------------------------
def _score(tool, query):
    """小さいほど上位。一致しなければ None。"""
    label = tool.label.lower()
    words = label.replace("(", " ").replace(".", " ").split()
    if label.startswith(query):
        return 0
    if any(w.startswith(query) for w in words):
        return 1
    if "".join(w[0] for w in words).startswith(query):
        return 2
    if query in label:
        return 3
    text = "{} {} {}".format(label, tool.category, tool.description).lower()
    if all(part in text for part in query.split()):
        return 4
    return None


def search(query):
    query = query.strip().lower()
    hits = [(_score(tool, query), i, tool) for i, tool in enumerate(tool_list.TOOLS)]
    return [tool for score, _, tool in sorted(
        (h for h in hits if h[0] is not None), key=lambda h: h[:2])]


# ----------------------------------------------------------------------
# よく使う
# ----------------------------------------------------------------------
def _favorites_path():
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"),
                        "ssetk_favorites.json")


def load_favorites():
    try:
        with open(_favorites_path(), encoding="utf-8") as f:
            labels = [item.get("label") for item in json.load(f)]
    except (OSError, ValueError):
        return []
    tools = {tool.label: tool for tool in tool_list.TOOLS}
    return [tools[label] for label in labels if label in tools]


def save_favorites(tools):
    data = [{"icon": t.icon, "label": t.label, "tooltip": t.description} for t in tools]
    with open(_favorites_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
class KeyDelegate(QtWidgets.QStyledItemDelegate):
    """ツール名の右端に、設定済みのHotkeysを薄く書く。"""

    def paint(self, painter, option, index):
        super(KeyDelegate, self).paint(painter, option, index)
        keys = index.data(ROLE + 1)
        if keys:
            painter.save()
            painter.setPen(QtGui.QColor("#9A9A9A"))
            painter.drawText(option.rect.adjusted(0, 0, -_px(8), 0),
                             int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter), keys)
            painter.restore()


class Launcher(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super(Launcher, self).__init__(
            parent, QtCore.Qt.Popup | QtCore.Qt.FramelessWindowHint)
        self.setObjectName("ssetkLauncher")
        self.setAttribute(QtCore.Qt.WA_StyledBackground)
        self.setStyleSheet(STYLE)
        self.setFixedSize(_px(452), _px(430))
        self._tool = None           # 実行対象
        self._favorites = []

        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("検索…")
        self.search.textChanged.connect(self._refresh_tools)
        self.search.installEventFilter(self)
        top = QtWidgets.QHBoxLayout()
        top.setContentsMargins(_px(8), _px(8), _px(8), 0)
        top.addWidget(self.search, 1)
        self.hotkey_button = QtWidgets.QToolButton(self)
        self.hotkey_button.setText("Hotkeys")
        self.hotkey_button.ensurePolished()
        self.hotkey_button.setMinimumWidth(      # 文字が切れないように
            self.hotkey_button.fontMetrics().boundingRect("Hotkeys").width() + _px(14))
        self.hotkey_button.setToolTip("設定済みのHotkeysの一覧、書き出し、読み込み")
        self.hotkey_button.setFocusPolicy(QtCore.Qt.NoFocus)
        self.hotkey_button.clicked.connect(lambda: self._open(hotkeys.show_list))
        top.addWidget(self.hotkey_button)

        self.favorite_row = QtWidgets.QHBoxLayout()
        self.favorite_row.setContentsMargins(_px(8), 0, _px(8), 0)
        self.favorite_row.setSpacing(_px(2))

        self.categories = self._make_list("categories")
        self.categories.setFixedWidth(_px(134))
        self.categories.setIconSize(QtCore.QSize(_px(16), _px(16)))
        self.categories.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        for category in tool_list.CATEGORIES:
            self.categories.addItem(QtWidgets.QListWidgetItem(
                _icon(tool_list.CATEGORY_ICONS[category]), category))
        self.categories.currentRowChanged.connect(self._on_category)
        # 斜めにマウスを動かしたとき、通り道の分類に切り替わらないよう少し待つ
        self._hover_row = -1
        self._hover_timer = QtCore.QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(90)
        self._hover_timer.timeout.connect(self._apply_hover)
        self.categories.itemEntered.connect(self._on_category_hover)
        self.categories.itemClicked.connect(self.categories.setCurrentItem)

        self.tools = self._make_list("tools")
        self.tools.setIconSize(QtCore.QSize(_px(18), _px(18)))
        self.tools.setItemDelegate(KeyDelegate(self.tools))
        self.tools.itemEntered.connect(self._on_tool_hover)
        self.tools.currentItemChanged.connect(
            lambda item, _old: item and self._describe(item.data(ROLE)))
        self.tools.itemClicked.connect(lambda item: self.run(item.data(ROLE)))
        self.tools.viewport().installEventFilter(self)      # 右クリック

        body = QtWidgets.QHBoxLayout()
        body.setContentsMargins(_px(4), 0, _px(4), 0)
        body.setSpacing(_px(4))
        body.addWidget(self.categories)
        body.addWidget(self.tools, 1)

        footer = QtWidgets.QWidget()
        footer.setObjectName("footer")
        footer.setAttribute(QtCore.Qt.WA_StyledBackground)
        footer.setFixedHeight(_px(62))
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("title")
        self.description = QtWidgets.QLabel()
        self.description.setWordWrap(True)
        self.description.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        footer_layout = QtWidgets.QVBoxLayout(footer)
        footer_layout.setContentsMargins(_px(10), _px(5), _px(10), _px(4))
        footer_layout.setSpacing(_px(1))
        footer_layout.addWidget(self.title)
        footer_layout.addWidget(self.description, 1)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(_px(6))
        layout.addLayout(top)
        layout.addLayout(self.favorite_row)
        layout.addLayout(body, 1)
        layout.addWidget(footer)
        self.categories.setCurrentRow(0)

    def _make_list(self, name):
        widget = QtWidgets.QListWidget()
        widget.setObjectName(name)
        widget.setMouseTracking(True)
        widget.setFocusPolicy(QtCore.Qt.NoFocus)       # 入力は常に検索欄へ
        widget.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        widget.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        widget.setUniformItemSizes(True)
        return widget

    # -- 表示 ----------------------------------------------------------
    def popup(self, pos):
        self.search.clear()
        self._refresh_favorites()
        self._refresh_tools()
        screen = QtWidgets.QApplication.screenAt(pos) or QtWidgets.QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(max(area.left(), min(pos.x(), area.right() - self.width())),
                  max(area.top(), min(pos.y(), area.bottom() - self.height())))
        self.show()
        self.activateWindow()
        self.search.setFocus(QtCore.Qt.PopupFocusReason)

    def _refresh_favorites(self):
        favorites = load_favorites()[:MAX_FAVORITES]
        if favorites == self._favorites and self.favorite_row.count():
            return
        self._favorites = favorites
        while self.favorite_row.count():
            widget = self.favorite_row.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        for tool in favorites:
            button = QtWidgets.QToolButton()
            button.setIcon(_icon(tool.icon))
            button.setIconSize(QtCore.QSize(_px(22), _px(22)))
            button.setToolTip(tool.label)
            button.setFocusPolicy(QtCore.Qt.NoFocus)
            button.clicked.connect(lambda checked=False, t=tool: self.run(t))
            button.setProperty("ssetkTool", tool_list.TOOLS.index(tool))
            button.installEventFilter(self)
            self.favorite_row.addWidget(button)
        if not favorites:
            self.favorite_row.addWidget(
                QtWidgets.QLabel("ツールを右クリックすると、ここに「よく使う」として並びます"))
        self.favorite_row.addStretch(1)

    def _refresh_tools(self, *_):
        query = self.search.text().strip()
        self.categories.setEnabled(not query)
        if query:
            tools = search(query)
        else:
            row = max(self.categories.currentRow(), 0)
            category = tool_list.CATEGORIES[row]
            tools = [t for t in tool_list.TOOLS if t.category == category]
        self.tools.clear()
        for tool in tools:
            item = QtWidgets.QListWidgetItem(_icon(tool.icon), tool.label)
            item.setData(ROLE, tool)
            item.setData(ROLE + 1, ", ".join(key for _area, key in hotkeys.shortcuts(tool)))
            item.setToolTip(tool.description)
            self.tools.addItem(item)
        if tools:
            self.tools.setCurrentRow(0)
            self.tools.scrollToTop()
        else:
            self._tool = None
            self.title.setText("見つかりません")
            self.description.setText("英語名、日本語の説明、頭文字で検索できます。")

    def _describe(self, tool):
        self._tool = tool
        self.title.setText("{}   ‹ {} ›".format(tool.label, tool.category))
        keys = "  ".join("[{}: {}]".format(*pair) for pair in hotkeys.shortcuts(tool))
        self.description.setText((tool.description.replace("\n", " ") + "\n" + keys).strip())

    # -- マウス --------------------------------------------------------
    def _on_category(self, _row):
        if not self.search.text().strip():
            self._refresh_tools()

    def _on_category_hover(self, item):
        self._hover_row = self.categories.row(item)
        self._hover_timer.start()

    def _apply_hover(self):
        if self.categories.underMouse() and not self.search.text().strip():
            self.categories.setCurrentRow(self._hover_row)

    def _on_tool_hover(self, item):
        self.tools.setCurrentItem(item)
        self._describe(item.data(ROLE))

    def _context_menu(self, obj, global_pos):
        """右クリックされたツールのメニューを出す。

        ポップアップの中では、Qtが渡すローカル座標がウィンドウ基準になり、
        別の行を指してしまう。必ず画面座標から求める。
        """
        index = obj.property("ssetkTool")
        if index is not None:
            self._favorite_menu(tool_list.TOOLS[index], global_pos)
            return
        item = self.tools.itemAt(self.tools.viewport().mapFromGlobal(global_pos))
        if item:
            self._favorite_menu(item.data(ROLE), global_pos)

    def _favorite_menu(self, tool, global_pos):
        menu = hou.qt.Menu()
        added = tool in load_favorites()
        action = menu.addAction("「よく使う」から外す" if added else "「よく使う」に追加")
        menu.addSeparator()
        shortcut = menu.addAction(
            "Hotkeysを変更…" if hotkeys.shortcuts(tool) else "Hotkeysを設定…")
        chosen = menu.exec_(global_pos)
        if chosen == action:
            self.toggle_favorite(tool)
        elif chosen == shortcut:
            self._open(lambda: hotkeys.edit(tool))

    def _open(self, function):
        self.hide()
        QtCore.QTimer.singleShot(0, function)

    def toggle_favorite(self, tool):
        favorites = load_favorites()
        if tool in favorites:
            favorites.remove(tool)
        else:
            favorites.append(tool)
        save_favorites(favorites)
        self._refresh_favorites()

    # -- キーボード ----------------------------------------------------
    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is not self.search:
            if kind == QtCore.QEvent.ContextMenu:
                self._context_menu(obj, event.globalPos())
                return True
            if kind == QtCore.QEvent.Enter:
                index = obj.property("ssetkTool")
                if index is not None:
                    self._describe(tool_list.TOOLS[index])
            elif kind == QtCore.QEvent.Leave and self.tools.currentItem():
                self._describe(self.tools.currentItem().data(ROLE))
            return False
        if kind != QtCore.QEvent.KeyPress:
            return False

        key, empty = event.key(), not self.search.text()
        if key == QtCore.Qt.Key_Backtab:
            if not event.isAutoRepeat():
                self.hide()
        elif key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            if self.tools.currentItem():
                self.run(self.tools.currentItem().data(ROLE))
        elif key in (QtCore.Qt.Key_Down, QtCore.Qt.Key_Up):
            self._step(self.tools, 1 if key == QtCore.Qt.Key_Down else -1)
        elif key == QtCore.Qt.Key_Tab or (empty and key == QtCore.Qt.Key_Right):
            if empty:
                self._step(self.categories, 1)
        elif empty and key == QtCore.Qt.Key_Left:
            self._step(self.categories, -1)
        elif key == QtCore.Qt.Key_Escape:
            self.hide()
        else:
            return False
        return True

    @staticmethod
    def _step(widget, amount):
        if widget.count():
            widget.setCurrentRow((widget.currentRow() + amount) % widget.count())

    # -- 実行 ----------------------------------------------------------
    def run(self, tool):
        """先に閉じ、画面の操作がHoudiniへ戻ってから実行する。"""
        self.hide()
        QtCore.QTimer.singleShot(0, lambda: execute(tool))


def execute(tool):
    try:
        tool_list.resolve(tool.target)()
    except Exception as e:
        hou.ui.displayMessage(
            "{} の実行中にエラーが起きました。\n{}".format(tool.label, e),
            severity=hou.severityType.Error, details=traceback.format_exc(),
            title="SSE Toolkit")


def prewarm():
    """ウィンドウを作り、一度描いておく。初回の表示も速くなる。"""
    global _launcher
    if _launcher is None:
        _launcher = Launcher(hou.qt.mainWindow())
        _launcher._refresh_favorites()
        _launcher.grab()


def show():
    """マウスの位置に開く。ウィンドウは最初の1回だけ作る。"""
    prewarm()
    hotkeys.refresh()
    _launcher.popup(QtGui.QCursor.pos())
    return _launcher
