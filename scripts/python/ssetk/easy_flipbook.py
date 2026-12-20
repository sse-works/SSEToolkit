# -*- coding: utf-8 -*-
"""
Easy Flipbook

ビューポートのFlipbookをmp4で書き出し、メモと、選択ノードの変更パラメータを一緒に残す。
書き出したもの（テイク）は一覧で見返せて、テイクの間で変わったパラメータも分かる。

    $HIP/../flip/$HIPNAME_日時.mp4          動画
    $HIP/../flip/_takes/$HIPNAME_日時.json  メモとパラメータ
    $HIP/../flip/_takes/$HIPNAME_日時.jpg   サムネイル

出力先のフォルダは画面で変えられる。設定はすべてのシーンで共通。
"""
import datetime
import glob
import json
import os
import shutil
import subprocess
import tempfile

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, style
from ssetk.parms_on_sticky import changed_values

TITLE = "Easy Flipbook"
DEFAULT_FOLDER = "$HIP/../flip"
RANGE_MODES = ("再生範囲", "手入力")
PLAYBACK, MANUAL = range(2)
MAX_CHANGES = 2         # 一覧の1行に出す変更点の数


# ----------------------------------------------------------------------
# 書き出し
# ----------------------------------------------------------------------
def _settings_path():
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"), "ssetk_flipbook.json")


def load_folder():
    """出力先の設定。変数は展開しないまま返す。空なら DEFAULT_FOLDER を使う。"""
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            return str(json.load(f)["folder"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def save_folder(folder):
    _write_json(_settings_path(), {"folder": folder})


def flip_folder(setting=""):
    """実際のフォルダ。相対パスは $HIP からとみなす。"""
    return os.path.normpath(os.path.join(
        hou.text.expandString("$HIP"), hou.text.expandString(setting or DEFAULT_FOLDER)))


def output_path(folder):
    stamp = datetime.datetime.now().strftime("%Y.%m.%d_%H.%M.%S")
    return os.path.join(folder, "{}_{}.mp4".format(
        hou.text.expandString("$HIPNAME"), stamp))


def _write_json(path, data):
    """途中で失敗しても元のファイルが壊れないよう、別名で書いてから置き換える。"""
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(path + ".tmp", path)


def capture(viewer, folder, start, end):
    """ビューポートをjpgの連番で書き出す。"""
    settings = viewer.flipbookSettings().stash()
    settings.frameRange((start, end))
    settings.frameIncrement(1)
    settings.output(os.path.join(folder, "frame.$F4.jpg").replace("\\", "/"))
    settings.outputToMPlay(False)
    viewer.flipbook(viewer.curViewport(), settings)


def encode(ffmpeg, folder, start, video):
    """連番をmp4にまとめる。失敗したら RuntimeError。"""
    command = [
        ffmpeg, "-y", "-loglevel", "error",
        "-framerate", str(hou.fps()), "-start_number", str(start),
        "-i", os.path.join(folder, "frame.%04d.jpg"),
        # H.264は縦横とも偶数でないと書き出せないので、端を1ピクセル切る
        "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", video,
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=flags)
    if result.returncode:
        raise RuntimeError("FFmpegでエラーが起きました。\n" +
                           result.stdout.decode("utf-8", "replace"))


def save_thumbnail(folder, target):
    """連番の真ん中の1枚を、小さくして残す。"""
    images = sorted(glob.glob(os.path.join(folder, "frame.*.jpg")))
    if images:
        image = QtGui.QImage(images[len(images) // 2])
        image.scaledToWidth(320, QtCore.Qt.SmoothTransformation).save(target)


# ----------------------------------------------------------------------
# テイクの記録
# ----------------------------------------------------------------------
def _side_file(video, extension):
    folder, name = os.path.split(video)
    return os.path.join(folder, "_takes", os.path.splitext(name)[0] + extension)


def make_take(viewer, ffmpeg, start, end, video, note="", nodes=()):
    # 値は書き出す前のフレームで記録する
    take = {"frames": [start, end], "fps": hou.fps(), "note": note,
            "parms": {node.path(): changed_values(node) for node in nodes}}
    takes_folder = os.path.dirname(_side_file(video, ""))
    if not os.path.isdir(takes_folder):
        os.makedirs(takes_folder)
    folder = tempfile.mkdtemp(prefix="ssetk_flipbook_")
    try:
        capture(viewer, folder, start, end)
        encode(ffmpeg, folder, start, video)
        save_thumbnail(folder, _side_file(video, ".jpg"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    _write_json(_side_file(video, ".json"), take)


def save_note(video, note):
    """メモだけを書き換える。記録のないmp4には、メモだけの記録を作る。"""
    path, take = _side_file(video, ".json"), {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            take = json.load(f)
    elif not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    take["note"] = note
    _write_json(path, take)


def load_takes(folder):
    """新しい順に返す。記録のないmp4も、動画だけのテイクとして並べる。"""
    takes = []
    for video in glob.glob(os.path.join(glob.escape(folder), "*.mp4")):
        try:
            with open(_side_file(video, ".json"), encoding="utf-8") as f:
                take = json.load(f)
        except (OSError, ValueError):
            take = {}
        take["video"] = video
        take["time"] = os.path.getmtime(video)
        takes.append(take)
    return sorted(takes, key=lambda t: t["time"], reverse=True)


def compare(old, new):
    """2つのテイクで値の違うパラメータを ["ノード/名前: 前 → 後", ...] で返す。

    片方だけで記録したノードは比べられないので、そのことだけを書く。
    """
    before, after = old.get("parms", {}), new.get("parms", {})
    lines = []
    for path in sorted(set(before) | set(after)):
        if path not in before or path not in after:
            lines.append("{}: {}だけに記録があります".format(
                path, "古いテイク" if path in before else "新しいテイク"))
            continue
        a, b = before[path], after[path]
        for name in sorted(set(a) | set(b)):
            if a.get(name) != b.get(name):
                lines.append("{}/{}: {} → {}".format(
                    path.rsplit("/", 1)[-1], name,
                    a.get(name, "(初期値)"), b.get(name, "(初期値)")))
    return lines


def short_changes(changes):
    """一覧の1行に収まる形にする。"""
    if changes is None:
        return "パラメータの記録なし"
    if not changes:
        return "変更なし"
    if not isinstance(changes, list):
        return changes
    text = "、".join(" ".join(line.split()) for line in changes[:MAX_CHANGES])
    rest = len(changes) - MAX_CHANGES
    return text + ("　ほか{}個".format(rest) if rest > 0 else "")


def describe_nodes(nodes):
    """記録するノードと、初期値から変えたパラメータの数。"""
    count = sum(not parm.isAtDefault() for node in nodes for parm in node.parms())
    others = " ほか{}ノード".format(len(nodes) - 1) if len(nodes) > 1 else ""
    return "{}{}（変更{}個）".format(nodes[0].name(), others, count)


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
class TakeRow(QtWidgets.QWidget):
    """テイク1つ分。メモ、日時、1つ前の記録から変わったパラメータを並べる。"""

    def __init__(self, take, changes, play, menu):
        super(TakeRow, self).__init__()
        self.setObjectName("takeRow")
        size = QtCore.QSize(style.px(112), style.px(63))
        thumbnail = QtWidgets.QLabel()
        thumbnail.setFixedSize(size)
        thumbnail.setAlignment(QtCore.Qt.AlignCenter)
        pixmap = QtGui.QPixmap(_side_file(take["video"], ".jpg"))
        if not pixmap.isNull():
            thumbnail.setPixmap(pixmap.scaled(
                size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))

        stamp = datetime.datetime.fromtimestamp(take["time"]).strftime("%m/%d %H:%M")
        if "frames" in take:
            stamp += "    {}〜{}".format(*take["frames"])
        self.note_label = style.ElidedLabel(
            take.get("note") or os.path.basename(take["video"]), "strong")
        changed = isinstance(changes, list) and bool(changes)
        self.changes_label = style.ElidedLabel(
            short_changes(changes), "accent" if changed else None)
        texts = QtWidgets.QVBoxLayout()
        texts.setSpacing(style.px(2))
        for widget in (self.note_label, style.label(stamp), self.changes_label):
            texts.addWidget(widget)

        self.play_button = style.button("再生", play, "chip")
        self.menu_button = style.button("…", menu, "chip")
        self.menu_button.setToolTip("メモの編集など（右クリックでも開けます）")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(*[style.px(4)] * 4)
        layout.setSpacing(style.px(8))
        layout.addWidget(thumbnail)
        layout.addLayout(texts, 1)
        layout.addWidget(self.play_button)
        layout.addWidget(self.menu_button)

    def show_buttons(self, visible):
        self.play_button.setVisible(visible)
        self.menu_button.setVisible(visible)


class EasyFlipbook(style.Window):
    def __init__(self, parent=None):
        super(EasyFlipbook, self).__init__(TITLE, 620, 680, parent)
        self.takes = []
        self.folder = load_folder()
        self._shown_folder = None
        self._selection = None

        self.range_mode = QtWidgets.QComboBox()
        self.range_mode.addItems(RANGE_MODES)
        self.range_mode.setToolTip(
            "mp4に書き出すフレームの範囲\n"
            "再生範囲: 今の再生範囲に自動で合わせる\n"
            "手入力: 右の数値を直接決める（数値を変えると、自動でこれになる）")
        self.start, self.end = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for spin in (self.start, self.end):
            spin.setRange(-1000000, 1000000)
            spin.valueChanged.connect(lambda *_: self.range_mode.setCurrentIndex(MANUAL))
        self.range_mode.currentIndexChanged.connect(lambda *_: self._follow_range())
        self.export_button = style.button("書き出す", self.export, "primary")

        self.folder_edit = QtWidgets.QLineEdit(self.folder or DEFAULT_FOLDER)
        self.folder_edit.setPlaceholderText(DEFAULT_FOLDER)
        self.folder_edit.editingFinished.connect(self.change_folder)
        self.note = QtWidgets.QLineEdit()
        self.note.setPlaceholderText("例: 粘性を上げた（あとからでも直せます）")
        self.note.returnPressed.connect(self.export)
        self.record = QtWidgets.QCheckBox("パラメータも記録")
        self.record.setToolTip("選択ノードの、初期値から変えたパラメータを、動画と一緒に残す")
        self.record.setChecked(True)
        self.record.toggled.connect(lambda *_: self._sync(True))
        self.target = style.ElidedLabel("", "accent")
        self.no_target = style.label(
            "ノードが選択されていません（動画だけを書き出します）", "warning")

        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(style.px(8))
        grid.setColumnStretch(1, 1)
        frames = style.row(self.range_mode, self.start, style.label("〜"), self.end)
        frames.addWidget(self.export_button)
        folder = style.row(self.folder_edit, style.button("選ぶ", self.choose_folder),
                           style.button("開く", self.open_folder), stretch=False)
        record = style.row(self.record, stretch=False)
        record.addWidget(self.target, 1)
        record.addWidget(self.no_target, 1)
        for row, (title, layout) in enumerate((("出力範囲", frames), ("出力先", folder))):
            grid.addWidget(style.label(title), row, 0)
            grid.addLayout(layout, row, 1)
        grid.addWidget(style.label("メモ"), 2, 0)
        grid.addWidget(self.note, 2, 1)
        grid.addLayout(record, 3, 1)
        self.body.addLayout(grid)

        self.ffmpeg_warning = style.label(
            "FFmpegが見つからないので、書き出せません。インストールしてPATHに追加し、"
            "Houdiniを再起動してください。", "warning")
        self.ffmpeg_warning.setWordWrap(True)
        self.body.addWidget(self.ffmpeg_warning)
        self.ffmpeg_warning.setVisible(shutil.which("ffmpeg") is None)

        self.body.addWidget(style.label(
            "テイク　（Ctrl+クリックで2つ選ぶと、違いを比べられます）", "caption"))
        self.list = QtWidgets.QListWidget()
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.list.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.list.setResizeMode(QtWidgets.QListView.Adjust)     # 行の幅を、一覧の幅に合わせ直す
        self.list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.itemSelectionChanged.connect(self.show_details)
        self.list.itemDoubleClicked.connect(
            lambda item: self.play(self.takes[self.list.row(item)]))
        self.body.addWidget(self.list, 4)

        self.detail_title = style.label("", "caption")
        self.details = QtWidgets.QPlainTextEdit()
        self.details.setReadOnly(True)
        self.body.addWidget(self.detail_title)
        self.body.addWidget(self.details, 1)

        # 選択ノードと再生範囲の変化を、開いている間だけ見る
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._sync)
        self._sync(True)

    # -- 今の状態に合わせる --------------------------------------------
    def showEvent(self, event):
        super(EasyFlipbook, self).showEvent(event)
        self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super(EasyFlipbook, self).hideEvent(event)

    def enterEvent(self, event):
        self._sync(True)
        super(EasyFlipbook, self).enterEvent(event)

    def _sync(self, force=False):
        """force でなければ、パラメータの数え直しは選択ノードが変わったときだけ。"""
        self._follow_range()
        if flip_folder(self.folder) != self._shown_folder:
            self.refresh()          # 別のシーンを開いて、$HIP が変わった
        nodes = hou.selectedNodes()
        selection = [node.path() for node in nodes]
        if not force and selection == self._selection:
            return
        self._selection = selection
        self.target.set_full_text(describe_nodes(nodes) if nodes else "")
        self.target.setVisible(self.record.isChecked() and bool(nodes))
        self.no_target.setVisible(self.record.isChecked() and not nodes)

    def _follow_range(self):
        if self.range_mode.currentIndex() != PLAYBACK:
            return
        for spin, value in zip((self.start, self.end), hou.playbar.playbackRange()):
            blocked = spin.blockSignals(True)
            spin.setValue(int(value))
            spin.blockSignals(blocked)

    # -- 出力先 --------------------------------------------------------
    def change_folder(self):
        text = self.folder_edit.text().strip()
        folder = "" if text == DEFAULT_FOLDER else text
        self.folder_edit.setText(folder or DEFAULT_FOLDER)
        if folder == self.folder:
            return
        self.folder = folder
        self.refresh()
        try:
            save_folder(folder)
        except OSError as e:
            common.message("出力先の設定を保存できませんでした。\n{}".format(e), TITLE, True)

    def choose_folder(self):
        start = flip_folder(self.folder)
        path = hou.ui.selectFile(
            start_directory=(start if os.path.isdir(start)
                             else hou.text.expandString("$HIP")).replace("\\", "/"),
            title="Easy Flipbookの出力先", file_type=hou.fileType.Directory)
        if path:
            self.folder_edit.setText(path.rstrip("/") or path)
            self.change_folder()

    def open_folder(self):
        folder = flip_folder(self.folder)
        if os.path.isdir(folder):
            common.open_path(folder)
        else:
            common.message("まだフォルダがありません。書き出すと作られます。\n" + folder, TITLE)

    # -- 一覧 ----------------------------------------------------------
    def refresh(self, select=0):
        self._shown_folder = flip_folder(self.folder)
        self.folder_edit.setToolTip(
            "今の出力先: {}\n$HIP などの変数が使えます。空にすると {} に戻ります。".format(
                self._shown_folder, DEFAULT_FOLDER))
        self.takes = load_takes(self._shown_folder)
        self.list.blockSignals(True)
        self.list.clear()
        for index, take in enumerate(self.takes):
            row = TakeRow(take, self._changes(index),
                          lambda take=take: self.play(take),
                          lambda take=take: self._show_menu(take, QtGui.QCursor.pos()))
            item = QtWidgets.QListWidgetItem()
            item.setToolTip(take["video"])
            item.setSizeHint(QtCore.QSize(0, row.sizeHint().height() + style.px(6)))
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
        self.list.blockSignals(False)
        if self.takes:
            self.list.setCurrentRow(min(select, len(self.takes) - 1))
        self.show_details()

    def _previous(self, index):
        """記録のある、1つ前のテイク。なければ None。"""
        return next((t for t in self.takes[index + 1:] if t.get("parms")), None)

    def _changes(self, index):
        """一覧に出す変更点。記録がなければ None、比べる相手がなければ文字列。"""
        new, old = self.takes[index], self._previous(index)
        if not new.get("parms"):
            return None
        return "最初の記録" if old is None else compare(old, new)

    def show_details(self):
        rows = sorted(self.list.row(item) for item in self.list.selectedItems())
        for index in range(self.list.count()):
            self.list.itemWidget(self.list.item(index)).show_buttons(index in rows)
        if not rows:
            self.detail_title.setText("")
            self.details.setPlainText(
                "" if self.takes else "まだテイクがありません。「書き出す」で最初のテイクを作れます。")
            return
        new = self.takes[rows[0]]
        if len(rows) > 1:
            old = self.takes[rows[-1]]
            title = "選んだ2つのテイクの違い" if len(rows) == 2 else "選んだ中で、最初と最後のテイクの違い"
        else:
            old, title = self._previous(rows[0]), "1つ前の記録との違い"
        if not new.get("parms"):
            self.detail_title.setText("パラメータ")
            self.details.setPlainText("このテイクには、パラメータの記録がありません。")
        elif old is None:
            self.detail_title.setText("記録したパラメータ")
            self.details.setPlainText("\n".join(
                "{}/{}: {}".format(path.rsplit("/", 1)[-1], name, value)
                for path, values in new["parms"].items() for name, value in values.items())
                or "初期値から変えたパラメータはありません。")
        else:
            self.detail_title.setText(title)
            self.details.setPlainText(
                "\n".join(compare(old, new)) or "変わったパラメータはありません。")

    # -- テイクの操作 --------------------------------------------------
    def play(self, take):
        common.open_path(take["video"])

    def edit_note(self, take):
        button, text = hou.ui.readInput(
            "メモ", buttons=("保存", "キャンセル"), close_choice=1, title=TITLE,
            initial_contents=take.get("note", ""))
        if button != 0:
            return
        try:
            save_note(take["video"], text.strip())
        except (OSError, ValueError) as e:
            common.message("メモを保存できませんでした。\n{}".format(e), TITLE, True)
            return
        self.refresh(self.takes.index(take))

    def _menu(self, take):
        menu = QtWidgets.QMenu(self)
        for label, function in (("再生", lambda: self.play(take)),
                                ("メモを編集", lambda: self.edit_note(take)),
                                ("フォルダを開く", self.open_folder)):
            menu.addAction(label).triggered.connect(lambda *_, f=function: f())
        return menu

    def _show_menu(self, take, position):
        menu = self._menu(take)
        menu.exec_(position)
        menu.deleteLater()

    def _context_menu(self, position):
        item = self.list.itemAt(position)
        if item is not None:
            self._show_menu(self.takes[self.list.row(item)],
                            self.list.viewport().mapToGlobal(position))

    # -- 書き出し ------------------------------------------------------
    def export(self):
        self.change_folder()
        self._sync(True)
        try:
            ffmpeg = shutil.which("ffmpeg")
            if ffmpeg is None:
                raise RuntimeError("FFmpegが見つかりません。\n"
                                   "FFmpegをインストールし、PATHに追加してください。")
            if self.end.value() < self.start.value():
                raise RuntimeError("終了フレームが開始フレームより前です。")
            viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
            if viewer is None:
                raise RuntimeError("Scene Viewを開いてから実行してください。")
            nodes = hou.selectedNodes() if self.record.isChecked() else ()
            self.hide()         # ビューポートに重ならないようにする
            try:
                make_take(viewer, ffmpeg, self.start.value(), self.end.value(),
                          output_path(flip_folder(self.folder)), self.note.text().strip(), nodes)
            finally:
                self.show()
        except (RuntimeError, OSError, hou.Error) as e:
            common.message(str(e), TITLE, True)
            return
        self.note.clear()
        self.refresh()


def run():
    return common.show_window(EasyFlipbook)
