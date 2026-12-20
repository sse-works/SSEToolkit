# -*- coding: utf-8 -*-
"""シーンの読み込みと保存をするツール。"""
import glob
import os
import shutil

import hou
from hutil.Qt import QtWidgets

from ssetk import common


def reload_scene():
    title = "Reload Scene"
    if hou.hipFile.isNewFile():
        common.message("シーンがまだ保存されていません。", title)
        return
    if hou.ui.displayMessage("保存せずにシーンを読み直します。\n保存していない変更は失われます。",
                             buttons=("読み直す", "キャンセル"), default_choice=1, close_choice=1,
                             severity=hou.severityType.Warning, title=title) == 0:
        try:
            hou.hipFile.load(hou.hipFile.path(), suppress_save_prompt=True)
        except hou.LoadWarning as e:
            common.message(e.instanceMessage(), title)


def backup_scene():
    """保存済みのhipファイルを、同じ場所の backup_self フォルダにコピーする。"""
    title = "Self Backup"
    if hou.hipFile.isNewFile():
        common.message("先にシーンを保存してください。", title, True)
        return None
    source = hou.hipFile.path()
    folder = os.path.join(os.path.dirname(source), "backup_self")
    target = os.path.join(folder, os.path.basename(source))
    try:
        os.makedirs(folder, exist_ok=True)
        shutil.copy2(source, target)
    except OSError as e:
        common.message(str(e), title, True)
        return None
    note = "\n\n保存していない変更は含まれません。" if hou.hipFile.hasUnsavedChanges() else ""
    common.message("コピーしました。\n{}{}".format(target, note), title)
    return target


# ---- 読み込み ------------------------------------------------------------
def extract_from_hip():
    """別のhipから、名前の合うノードを今のシーンに読み込む。"""
    title = "Extract from Other HIP"
    path = hou.ui.selectFile(title=title, file_type=hou.fileType.Hip,
                             pattern="*.hip *.hiplc *.hipnc", chooser_mode=hou.fileChooserMode.Read)
    if not path:
        return
    button, pattern = hou.ui.readInput(
        "読み込むノード（* はすべて。例: /obj/geo1）", buttons=("上書きで読み込む", "別名で読み込む", "キャンセル"),
        default_choice=0, close_choice=2, title=title, initial_contents="*",
        help="上書き: 同じ名前のノードを置き換えます。")
    if button == 2:
        return
    try:
        hou.hipFile.merge(hou.text.expandString(path), node_pattern=pattern or "*",
                          overwrite_on_conflict=(button == 0))
    except (hou.LoadWarning, hou.OperationFailed) as e:
        common.message(e.instanceMessage(), title)


def _choose_folder(caption):
    return QtWidgets.QFileDialog.getExistingDirectory(hou.qt.mainWindow(), caption)


def import_files(files, container, node_type, setup):
    """1つのgeoの中に、ファイルごとのノードとMergeを作る。"""
    geo = hou.node("/obj").createNode("geo", container)
    merge = geo.createNode("merge")
    for i, path in enumerate(files):
        node = geo.createNode(node_type)
        setup(node, path.replace("\\", "/"))
        merge.setInput(i, node)
    merge.setDisplayFlag(True)
    merge.setRenderFlag(True)
    geo.layoutChildren()
    geo.moveToGoodPosition()
    return geo


def _find(folder, extensions):
    return sorted(p for e in extensions for p in glob.glob(os.path.join(glob.escape(folder), "*." + e)))


def import_objs():
    folder = _choose_folder("OBJ、FBXの入ったフォルダ")
    if not folder:
        return
    files = _find(folder, ("obj", "fbx"))
    if not files:
        common.message("objかfbxのファイルがありません。", "Batch Import Obj")
        return
    with hou.undos.group("Batch Import Obj"):
        import_files(files, "loader", "file", lambda n, p: n.parm("file").set(p))


def _setup_fbx(node, path):
    node.parm("bConvertYUp").set(1)
    node.parm("sFBXFile").set(path)
    node.parm("reload").pressButton()


def import_fbx_archives():
    """フォルダごとに1つのgeoを作る。SideFX Labsが必要。"""
    title = "Batch Import FBX Archive"
    node_type = "labs::fbx_archive_import"
    if hou.nodeType(hou.sopNodeTypeCategory(), node_type) is None:
        common.message("SideFX Labsが必要です。", title, True)
        return
    while True:
        folder = _choose_folder("FBXの入ったフォルダ（終わるときはキャンセル）")
        if not folder:
            return
        files = _find(folder, ("fbx",))
        if not files:
            common.message("fbxのファイルがありません。\n" + folder, title)
            continue
        with hou.undos.group(title):
            import_files(files, "fbx_loader", node_type, _setup_fbx)
