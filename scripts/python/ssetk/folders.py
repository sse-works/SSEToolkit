# -*- coding: utf-8 -*-
"""フォルダを開く、作るツール。"""
import glob
import os
import subprocess

import hou
from hutil.Qt import QtCore, QtWidgets

from ssetk import common

PROJECT_FOLDERS = "asset render flip comp"
HOUDINI_FOLDERS = ("comp", "render", "hip", "flip", "asset")


def _open_folder(path):
    if not path or not os.path.isdir(path):
        common.message("フォルダがありません。\n{}".format(path), error=True)
        return
    common.open_path(path)


def _open_text(path):
    if not path or not os.path.isfile(path):
        common.message("ファイルがありません。\n{}".format(path), error=True)
    elif os.name == "nt":       # .env などは、開くアプリが決まっていないことが多い
        subprocess.Popen(["notepad", os.path.normpath(path)])
    else:
        common.open_path(path)


def open_hip():
    _open_folder(hou.text.expandString("$HIP"))


def copy_hip():
    path = QtCore.QDir.toNativeSeparators(hou.text.expandString("$HIP"))
    common.clipboard().setText(path)
    hou.ui.setStatusMessage("コピーしました: " + path)


def open_cache():
    path = hou.getenv("CACHE")
    if not path:
        common.message("環境変数 CACHE が設定されていません。", error=True)
        return
    _open_folder(hou.text.expandString(path))


def open_pref():
    _open_folder(hou.text.expandString("$HOUDINI_USER_PREF_DIR"))


def open_env():
    _open_text(hou.text.expandString("$HOUDINI_USER_PREF_DIR/houdini.env"))


def open_home():
    _open_folder(os.path.expanduser("~"))


def open_toolkit():
    _open_folder(hou.getenv("SSETK"))


def package_json():
    """SSE Toolkitを読み込んでいるjsonを探す。"""
    folder = hou.text.expandString("$HOUDINI_USER_PREF_DIR/packages")
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        try:
            with open(path, encoding="utf-8-sig") as f:
                if '"SSETK"' in f.read():
                    return path
        except (OSError, UnicodeDecodeError):
            continue
    return None


def open_package_json():
    path = package_json()
    if path is None:
        common.message("設定フォルダの packages に、SSE Toolkitのjsonが見つかりませんでした。",
                       error=True)
        return
    _open_text(path)


def file_parms(nodes):
    """値の入っているファイルパラメータを返す。"""
    found = []
    for node in nodes:
        for parm in node.parms():
            template = parm.parmTemplate()
            if (template.type() == hou.parmTemplateType.String
                    and template.stringType() == hou.stringParmType.FileReference):
                try:
                    if parm.evalAsString():
                        found.append(parm)
                except hou.Error:
                    continue
    return found


def open_from_nodes():
    title = "Open Folder from Nodes"
    nodes = common.selected(title)
    if not nodes:
        return
    parms = file_parms(nodes)
    if not parms:
        common.message("ファイルのパスが入ったパラメータがありません。", title)
        return
    labels = ["{} - {} ({})".format(p.node().path(), p.description(), p.name()) for p in parms]
    for i in hou.ui.selectFromList(labels, title=title,
                                   message="フォルダを開くパラメータを選んでください"):
        _open_folder(os.path.dirname(hou.text.expandString(parms[i].evalAsString())))


def make_folders(root, names):
    """なければ作る。新しく作ったものを返す。"""
    created = []
    for name in names:
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            os.makedirs(path)
            created.append(path)
    return created


def _report(created):
    text = "\n".join(created) if created else "すべて、すでにあります。"
    common.message("作成したフォルダ:\n" + text, "Create Project Folder")


def create_next_to_hip():
    if hou.hipFile.isNewFile():
        common.message("先にシーンを保存してください。", error=True)
        return
    root = os.path.dirname(os.path.dirname(hou.hipFile.path()))
    button, text = hou.ui.readInput(
        "作るフォルダの名前（スペース区切り）\n場所: {}".format(root),
        buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
        title="Create Project Folder", initial_contents=PROJECT_FOLDERS)
    if button == 0 and text.split():
        try:
            _report(make_folders(root, text.split()))
        except OSError as e:
            common.message(str(e), error=True)


def create_in_selected():
    root = QtWidgets.QFileDialog.getExistingDirectory(
        hou.qt.mainWindow(), "houdiniフォルダを作る場所")
    if root:
        try:
            _report(make_folders(os.path.join(root, "houdini"), HOUDINI_FOLDERS))
        except OSError as e:
            common.message(str(e), error=True)
