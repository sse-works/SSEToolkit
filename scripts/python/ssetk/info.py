# -*- coding: utf-8 -*-
"""シーンやノードの情報を見るツール。"""
import datetime
import os
import webbrowser

import hou
from hutil.Qt import QtCore, QtWidgets

from ssetk import common

WEEKDAYS = "月火水木金土日"


def hip_info():
    title = "Whats hip?"
    saved = hou.getenv("_HIP_SAVETIME")
    if not saved:
        common.message("シーンがまだ保存されていません。", title)
        return
    try:
        time = datetime.datetime.strptime(saved, "%a %b %d %H:%M:%S %Y")
        saved = "{0.year}年{0.month}月{0.day}日({1}) {0:%H:%M:%S}".format(
            time, WEEKDAYS[time.weekday()])
    except ValueError:
        pass                    # 読めない形なら、そのまま見せる
    common.message("最後に保存したときの情報\n\n日時: {}\nHoudini: {}\nOS: {}".format(
        saved, hou.getenv("_HIP_SAVEVERSION"), hou.getenv("_HIP_SAVEPLATFORM")), title)


def references(node):
    """ノードを参照しているパラメータ。自分と、自分の中のノードは除く。"""
    inside = node.path() + "/"
    found = [p for p in node.parmsReferencingThis()
             if p.node() != node and not p.node().path().startswith(inside)]
    return sorted({p.path() for p in found})


def who_misses_me():
    title = "Who Misses Me?"
    for node in common.selected(title)[:1]:
        paths = references(node)
        common.message("{} を参照しているパラメータ: {}\n\n{}".format(
            node.path(), len(paths), "\n".join(paths)), title)


class ParmViewer(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(ParmViewer, self).__init__(parent)
        self.setWindowTitle("View Parms of Selected Node")
        self.resize(480, 480)
        self.changed_only = QtWidgets.QCheckBox("初期値から変えたものだけ")
        self.changed_only.setChecked(True)
        self.changed_only.toggled.connect(self.refresh)
        button = QtWidgets.QPushButton("選択ノードから読み直す")
        button.clicked.connect(self.refresh)
        self.text = QtWidgets.QPlainTextEdit()
        self.text.setReadOnly(True)
        layout = QtWidgets.QVBoxLayout(self)
        for widget in (self.changed_only, button, self.text):
            layout.addWidget(widget)
        self.refresh()

    def refresh(self, *_):
        lines = []
        for node in hou.selectedNodes():
            lines.append("[{}]".format(node.path()))
            for parm in node.parms():
                if self.changed_only.isChecked() and parm.isAtDefault():
                    continue
                try:
                    value = parm.evalAsString()
                except hou.Error:
                    value = parm.rawValue()
                lines.append("{}: {}".format(parm.name(), value))
            lines.append("")
        self.text.setPlainText("\n".join(lines) or "ノードを選択してください")


def view_parms():
    return common.show_window(ParmViewer)


WEBSITES = [
    ("エクスプレッション関数", "https://www.sidefx.com/ja/docs/houdini/expressions/index.html"),
    ("VEX関数", "https://www.sidefx.com/ja/docs/houdini/vex/functions/index.html"),
    ("VFX Camera Database", "https://vfxcamdb.com/"),
    ("cgwiki", "https://www.tokeru.com/cgwiki/Houdini"),
    ("Houdini Blueprint", "https://www.hdbp.io"),
    ("Houdini Advent Calendar 2022", "https://qiita.com/advent-calendar/2022/houdini"),
    ("FX HACK: Houdini Workflowについて",
     "https://fxnomemo.blogspot.com/2021/04/houdini-workflow.html"),
    ("Tech Art Challenge 2022",
     "https://www.sidefx.com/ja/community-main-menu/contests-jams/tech-art-challenge-2022/"),
    ("Tech Art Challenge 2021", "https://www.sidefx.com/ja/tech-art-challenge-2021/"),
    ("No More Retake", "http://nomoreretake.net/"),
    ("サルにもわかるHoudini", "https://ikatnek.blogspot.com/"),
]


class Websites(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(Websites, self).__init__(parent)
        self.setWindowTitle("Open Website")
        self.resize(560, 320)
        self.list = QtWidgets.QListWidget()
        for label, url in WEBSITES:
            item = QtWidgets.QListWidgetItem("{}    {}".format(label, url))
            item.setData(QtCore.Qt.UserRole, url)
            self.list.addItem(item)
        self.list.itemDoubleClicked.connect(self.open)
        button = QtWidgets.QPushButton("開く")
        button.clicked.connect(lambda: self.open(self.list.currentItem()))
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.list)
        layout.addWidget(button)

    def open(self, item):
        if item is not None:
            webbrowser.open(item.data(QtCore.Qt.UserRole))


def open_website():
    return common.show_window(Websites)


# ---- かかった時間 --------------------------------------------------------
def elapsed(parm, start, end):
    """最初と最後のフレームのファイルの、更新日時の差。"""
    times = [datetime.datetime.fromtimestamp(os.path.getmtime(parm.evalAtFrame(f)))
             for f in (start, end)]
    return datetime.timedelta(seconds=int((times[1] - times[0]).total_seconds()))


def _write_time(title, label, names):
    for node in common.selected(title):
        parm = next((node.parm(n) for n in names if node.parm(n)), None)
        if parm is None or node.parm("f1") is None:
            common.message("対応していないノードです: " + node.name(), title, True)
            continue
        try:
            time = elapsed(parm, node.evalParm("f1"), node.evalParm("f2"))
        except OSError as e:
            common.message("ファイルが見つかりません。\n{}".format(e.filename), title, True)
            continue
        with hou.undos.group(title):
            node.setComment("{}: {}".format(label, time))
            node.setGenericFlag(hou.nodeFlag.DisplayComment, True)


def caching_time():
    _write_time("Calc Caching Time", "Last Caching Time", ("sopoutput",))


def render_time():
    _write_time("Calc Render Time", "Last Rendering Time",
                ("RS_outputFileNamePrefix", "vm_picture", "picture"))


# ---- パラメータ ----------------------------------------------------------
def parameter_diff():
    try:
        import pyper.widgets.diff as diff
    except ImportError:
        common.message("SideFX Labsが必要です。", "Parameter Diff", True)
        return
    common._windows["parameter_diff"] = diff.run()      # 閉じられないように持っておく


def toggle_non_default():
    """パラメータエディタを、初期値から変えたものだけの表示に切り替える。"""
    for tab in hou.ui.paneTabs():
        if tab.type() == hou.paneTabType.Parm:
            on = not tab.filterEnabled()
            tab.setFilterEnabled(on)
            if on:
                tab.setFilterMode(hou.parmFilterMode.NonDefaultParms)
