# -*- coding: utf-8 -*-
"""いくつものツールで使う部品。"""
import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

_windows = {}


def message(text, title="SSE Toolkit", error=False):
    severity = hou.severityType.Error if error else hou.severityType.Message
    hou.ui.displayMessage(text, title=title, severity=severity)


def selected(title="SSE Toolkit"):
    """選択ノードを返す。何も選択していなければ、知らせてから空を返す。"""
    nodes = hou.selectedNodes()
    if not nodes:
        message("ノードを選択してください", title)
    return nodes


def show_window(cls):
    """ウィンドウを開く。前に開いたものがあれば、作り直して置き換える。"""
    old = _windows.pop(cls, None)
    if old is not None:
        old.close()
        old.deleteLater()
    window = _windows[cls] = cls(hou.qt.mainWindow())
    window.show()
    window.raise_()
    window.activateWindow()
    return window


def network_editor():
    editor = hou.ui.paneTabOfType(hou.paneTabType.NetworkEditor)
    if editor is None:
        message("ネットワークエディタを開いてから実行してください", error=True)
    return editor


def network_position():
    """(ネットワークエディタ, 位置) を返す。

    マウスがネットワークエディタの上ならその位置、違えば表示の中央。
    """
    pane = hou.ui.paneTabUnderCursor()
    if pane is not None and pane.type() == hou.paneTabType.NetworkEditor:
        return pane, pane.cursorPosition()
    editor = network_editor()
    return editor, editor.visibleBounds().center() if editor else None


def scene_viewer():
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None:
        message("Scene Viewを開いてから実行してください", error=True)
    return viewer


def open_path(path):
    """フォルダやファイルを、OSの標準のアプリで開く。"""
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))


def clipboard():
    return QtWidgets.QApplication.clipboard()
