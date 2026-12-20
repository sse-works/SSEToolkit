# -*- coding: utf-8 -*-
"""ノードを選ぶ、つなぐ、作る、直すツール。"""
import json
import os
import re
import tempfile

import hou

from ssetk import common

ISOLATE_KEY = "ssetk_isolated"


# ---- 選択 ----------------------------------------------------------------
def stream(nodes, upstream=True, downstream=True):
    """つながっているノードを、渡したノードも含めて返す。"""
    found = dict.fromkeys(nodes)
    for enabled, follow in ((upstream, lambda n: n.inputs()),
                            (downstream, lambda n: n.outputs())):
        queue = list(nodes) if enabled else []
        seen = set(queue)
        while queue:
            for other in follow(queue.pop()):
                if other is not None and other not in seen:
                    seen.add(other)
                    found[other] = None
                    queue.append(other)
    return list(found)


def _select_stream(upstream, downstream):
    for node in stream(common.selected(), upstream, downstream):
        node.setSelected(True)


def select_stream():
    _select_stream(True, True)


def select_upstream():
    _select_stream(True, False)


def select_downstream():
    _select_stream(False, True)


# ---- 貼り付け ------------------------------------------------------------
def copied_nodes():
    """コピーしたノード。Houdiniはコピーすると、クリップボードにパスを入れる。"""
    nodes = [hou.node(path) for path in common.clipboard().text().split()
             if path.startswith("/")]
    return [n for n in nodes if n is not None]


def render_path(node):
    """Fetchに渡すパス。キャッシュ系のノードは、中のROPを指す。"""
    for inside in ("render", "filecache/render", "for_Dive/export_alembic"):
        rop = node.node(inside)
        if rop is not None and rop.parm("execute") is not None:
            return rop.path()
    return node.path()


def _paste(type_name, prefix, parm, value):
    sources = copied_nodes()
    if not sources:
        common.message("先に、元にするノードをコピーしてください。")
        return []
    editor, position = common.network_position()
    if editor is None:
        return []
    parent = editor.pwd()
    if hou.nodeType(parent.childTypeCategory(), type_name) is None:
        common.message("このネットワークには {} を作れません。".format(type_name), error=True)
        return []
    created = []
    with hou.undos.group("Paste as " + type_name):
        for i, source in enumerate(sources):
            node = parent.createNode(type_name, prefix + source.name())
            node.parm(parm).set(value(source))
            node.setPosition(position + hou.Vector2(i * 2, 0))
            node.setSelected(True, clear_all_selected=(i == 0))
            created.append(node)
    return created


def paste_as_fetches():
    return _paste("fetch", "fetch_", "source", render_path)


def paste_as_object_merges():
    return _paste("object_merge", "merge_", "objpath1", lambda n: n.path())


def reference_with_object_merge():
    nodes = [n for n in common.selected() if isinstance(n, hou.SopNode)]
    created = []
    with hou.undos.group("Ref with Object Merge"):
        for i, source in enumerate(nodes):
            node = source.parent().createNode("object_merge", "IN_" + source.name())
            node.parm("objpath1").set(source.path())
            node.setPosition(source.position() + hou.Vector2(0, -1))
            node.setSelected(True, clear_all_selected=(i == 0))
            created.append(node)
    return created


# ---- つなぐ、作る --------------------------------------------------------
def connect_to_last():
    """最後に選択したノードの入力へ、それより前に選択したものを順につなぐ。"""
    items = [i for i in hou.selectedItems() if isinstance(i, hou.NetworkMovableItem)]
    if len(items) < 2 or not isinstance(items[-1], hou.Node):
        common.message("つなぐノードを順に選択し、最後に、つなぎ先のノードを選択してください。")
        return
    target, sources = items[-1], items[:-1]
    limit = target.type().maxNumInputs()
    if len(sources) > limit:
        common.message("{} の入力は {} 個までです。".format(target.name(), limit), error=True)
        return
    try:
        with hou.undos.group("Quick Node Connector"):
            for i, source in enumerate(sources):
                target.setInput(i, source)
    except hou.Error as e:
        common.message(e.instanceMessage(), error=True)


def create_null():
    """OUT_ のNullを作る。上流にDOP NetworkかFile Cacheがあれば、その名前を付ける。"""
    nodes = hou.selectedNodes()
    with hou.undos.group("Create Null"):
        if not nodes:
            editor, position = common.network_position()
            if editor is None:
                return None
            null = editor.pwd().createNode("null", "OUT_")
            null.setPosition(position)
        else:
            name, node, seen = "", nodes[0], set()
            while node is not None and node not in seen:
                seen.add(node)
                if node.type().nameComponents()[2] in ("dopnet", "filecache"):
                    name = node.name()
                    break
                inputs = node.inputs()
                node = inputs[0] if inputs else None
            null = nodes[0].createOutputNode("null")
            null.setName("OUT_" + name, unique_name=True)
        null.setCurrent(True, clear_all_selected=True)
    return null


def create_file_from_filecache():
    """File Cacheが読んでいるファイルを読む、Fileノードを作る。"""
    created = []
    for node in common.selected():
        if node.type().nameComponents()[2] != "filecache" or node.parm("sopoutput") is None:
            common.message("File Cacheを選択してください: " + node.name(), error=True)
            continue
        path = node.evalParm("sopoutput")
        if node.parm("filemethod") and node.evalParm("filemethod"):
            # パスを直接書いているとき。$OS は自分の名前になるので、元の名前にしておく
            path = node.parm("file").unexpandedString()
            path = path.replace("${OS}", node.name()).replace("$OS", node.name())
        elif node.parm("framestr") and node.evalParm("framestr"):
            frame = node.evalParm("framestr")
            head, found, tail = path.rpartition(frame)
            whole, _, sub = frame[1:].partition(".")
            token = "$FF" if sub else "$F{}".format(len(whole)) if len(whole) > 1 else "$F"
            if found:
                path = "{}.{}{}".format(head, token, tail)
        with hou.undos.group("Create File from Filecache"):
            name = re.sub(r"[^\w.-]", "_", node.name()) + "_file"
            new = node.parent().createNode("file", name)
            new.parm("file").set(path)
            for name in ("loadtype", "packedviewedit", "delayload"):
                if node.parm(name) and new.parm(name):
                    new.parm(name).set(node.evalParm(name))
            new.setPosition(node.position() + hou.Vector2(1, -1))
            new.setSelected(True, clear_all_selected=not created)
            created.append(new)
    return created


def create_matte_nulls():
    """Redshiftのマット設定をまとめて持つNullを、/obj に2つ作る。"""
    editor, position = common.network_position()
    if editor is None:
        return []
    created = []
    with hou.undos.group("Create RS Matte Parm Nulls"):
        for i, (name, alpha) in enumerate((("RS_MATTE_PARM", True),
                                           ("RS_MATTE_PARM__Invisible_to_camera", False))):
            node = hou.node("/obj").createNode("null", name)
            group = node.parmTemplateGroup()
            group.append(hou.ToggleParmTemplate("RS_objprop_matte_enable", "Matte Enable", True))
            if alpha:
                group.append(hou.FloatParmTemplate("RS_objprop_matte_alpha", "Matte Alpha", 1))
            node.setParmTemplateGroup(group)
            node.parm("picking").set(False)
            node.setColor(hou.Color(0, 0, 0))
            node.setDisplayFlag(False)
            node.setPosition(position + hou.Vector2(i * 3, 0))
            created.append(node)
    return created


def create_focus_rig():
    """カメラのピントの距離を、Nullまでの距離にする。"""
    created = []
    for camera in common.selected("Set Focus Rig"):
        parm = camera.parm("focus")
        redshift = [camera.parm("RS_campro_dof" + n)
                    for n in ("Enable", "UseHoudiniCamera", "Distance")]
        if all(redshift) and redshift[0].eval() and not redshift[1].eval():
            parm = redshift[2]
        if parm is None:
            common.message("カメラを選択してください: " + camera.name(), "Set Focus Rig", True)
            continue
        with hou.undos.group("Set Focus Rig"):
            null = camera.parent().createNode("null", "FOCUS_TARGET")
            null.setPosition(camera.position() + hou.Vector2(0, -1.5))
            null.parm("tz").set(-1)
            parm.deleteAllKeyframes()
            parm.setExpression('vlength(vtorigin(".", "../{}"))'.format(null.name()),
                               hou.exprLanguage.Hscript)
        created.append(null)
    return created


# ---- まとめて直す --------------------------------------------------------
def unlock_hard_locks():
    title = "Unlock all Hardlock"
    nodes = common.selected(title)
    if not nodes:
        return []
    unlocked = []
    with hou.undos.group(title):
        for root in nodes:
            for node in (root,) + root.allSubChildren():
                if isinstance(node, hou.SopNode) and node.isHardLocked():
                    try:
                        node.setHardLocked(False)
                        unlocked.append(node.path())
                    except hou.Error:       # ロックされたHDAの中は変更できない
                        continue
    common.message("解除したノード: {}\n\n{}".format(len(unlocked), "\n".join(unlocked)), title)
    return unlocked


def disable_load_from_disk():
    title = "Disable All Load from disk"
    editor = common.network_editor()
    if editor is None:
        return []
    changed = []
    with hou.undos.group(title):
        for node in editor.pwd().allSubChildren():
            if (isinstance(node, hou.SopNode)
                    and node.type().nameComponents()[2] == "filecache"
                    and node.parm("loadfromdisk") and node.evalParm("loadfromdisk")):
                try:
                    node.parm("loadfromdisk").set(False)
                    changed.append(node.path())
                except hou.Error:
                    continue
    common.message("OFFにしたFile Cache: {}\n\n{}".format(len(changed), "\n".join(changed)), title)
    return changed


def match_position():
    nodes = [n for n in hou.selectedNodes() if isinstance(n, hou.ObjNode)]
    if len(nodes) < 2:
        common.message("目標のオブジェクトを選択し、続けて、動かすオブジェクトを選択してください。")
        return
    target = nodes[0].worldTransform()
    with hou.undos.group("Match Obj Position"):
        for node in nodes[1:]:
            transform = node.worldTransform()
            for axis in range(3):
                transform.setAt(3, axis, target.at(3, axis))
            node.setWorldTransform(transform)


def isolate_selection():
    """選択オブジェクトだけを表示する。もう一度実行すると元に戻す。"""
    obj = hou.node("/obj")
    stored = obj.userData(ISOLATE_KEY)
    with hou.undos.group("Isolate Selection"):
        if stored:
            for path in json.loads(stored):
                node = hou.node(path)
                if node is not None:
                    node.setDisplayFlag(True)
            obj.destroyUserData(ISOLATE_KEY)
            return
        nodes = [n for n in hou.selectedNodes() if n.parent() == obj]
        if not nodes:
            common.message("/obj のオブジェクトを選択してください。", "Isolate Selection")
            return
        hidden = []
        for type_name in ("geo", "instance"):
            for node in hou.nodeType(hou.objNodeTypeCategory(), type_name).instances():
                keep = any(node == n or node.path().startswith(n.path() + "/") for n in nodes)
                if not keep and node.isDisplayFlagSet():
                    try:
                        node.setDisplayFlag(False)
                        hidden.append(node.path())
                    except hou.Error:
                        continue
        for node in nodes:
            if not node.isDisplayFlagSet():
                node.setDisplayFlag(True)
        if hidden:
            obj.setUserData(ISOLATE_KEY, json.dumps(hidden))


# ---- 開発用 --------------------------------------------------------------
def _copy_contents(source, target):
    """中身を、入口との接続も含めて写す。"""
    items = [i for i in source.allItems() if not isinstance(i, hou.SubnetIndirectInput)]
    if not items:
        return
    handle, path = tempfile.mkstemp(suffix=".cpio")
    os.close(handle)
    try:
        source.saveItemsToFile(items, path, save_hda_fallbacks=False)
        # 直接コピーすると、VOPなどの警告がエラーになって止まることがある
        target.loadItemsFromFile(path, ignore_load_warnings=True)
    finally:
        os.remove(path)
    # 入口はサブネットに最初からあるので、そこから出る線だけをつなぎ直す
    entrances = target.indirectInputs()
    for number, entrance in enumerate(source.indirectInputs()):
        for wire in entrance.outputConnections():
            copy = target.item(wire.outputItem().name())
            if copy is not None:
                copy.setInput(wire.inputIndex(), entrances[number])


def hda_to_subnet():
    """HDAを、同じ中身と値を持つサブネットに置き換える。"""
    created = []
    for node in common.selected("HDA to Subnet"):
        if node.type().definition() is None or not node.isNetwork():
            continue
        parent, name = node.parent(), node.name()
        with hou.undos.group("HDA to Subnet"):
            subnet = parent.createNode("subnet", run_init_scripts=False)
            if len(node.inputConnectors()) > len(subnet.inputConnectors()):
                subnet.destroy()
                common.message("入力が多すぎて、サブネットにできません: " + name, error=True)
                continue
            subnet.deleteItems(subnet.children())
            subnet.setParmTemplateGroup(node.parmTemplateGroup())
            _copy_contents(node, subnet)
            for parm in node.parms():
                other = subnet.parm(parm.name())
                if other is not None and not parm.isAtDefault():
                    try:
                        other.setFromParm(parm)
                    except hou.Error:
                        continue
            for wire in node.inputConnections():
                subnet.setInput(wire.inputIndex(), wire.inputItem(), wire.inputItemOutputIndex())
            for wire in node.outputConnections():
                wire.outputItem().setInput(wire.inputIndex(), subnet, wire.outputIndex())
            subnet.setPosition(node.position())
            subnet.setColor(node.color())
            for get, put in (("isDisplayFlagSet", "setDisplayFlag"),
                             ("isRenderFlagSet", "setRenderFlag")):
                if hasattr(node, get) and hasattr(subnet, put) and getattr(node, get)():
                    getattr(subnet, put)(True)
            node.destroy()
            subnet.setName(name, unique_name=True)
            subnet.setSelected(True, clear_all_selected=not created)
        created.append(subnet)
    if not created:
        common.message("HDAを選択してください。", "HDA to Subnet")
    return created


def add_script_block():
    """Pythonを書く欄と、それを実行するボタンを、ノードに追加する。"""
    for node in common.selected("Add Script Block"):
        group = node.parmTemplateGroup()
        if group.findFolder("Scripts") is None:
            group.append(hou.FolderParmTemplate("ssetk_scripts", "Scripts"))
        number = 1
        while group.find("ssetk_script{}".format(number)):
            number += 1
        name = "ssetk_script{}".format(number)
        code = hou.StringParmTemplate(
            name, "Python Script", 1, default_value=("# node = kwargs['node']",),
            tags={"editor": "1", "editorlang": "python"})
        button = hou.ButtonParmTemplate(
            name + "_run", "Run",
            script_callback="exec(kwargs['node'].evalParm('{}'), "
                            "{{'hou': hou, 'kwargs': kwargs, 'node': kwargs['node']}})".format(name),
            script_callback_language=hou.scriptLanguage.Python)
        group.appendToFolder("Scripts", code)
        group.appendToFolder("Scripts", button)
        with hou.undos.group("Add Script Block"):
            node.setParmTemplateGroup(group)


def unlock_all_sse():
    nodes = [n for n in hou.node("/").allSubChildren()
             if n.type().nameComponents()[2].startswith("sse_") and n.isLockedHDA()]
    with hou.undos.group("Unlock All SSE HDA"):
        done = 0
        for node in nodes:
            try:
                node.allowEditingOfContents()
                done += 1
            except hou.Error:               # ほかのロックされたHDAの中
                continue
    common.message("編集できる状態にしたSSEのHDA: {}".format(done), "Unlock All SSE HDA")


def force_cook():
    for node in common.selected("Force Cook"):
        try:
            node.cook(force=True)
        except hou.Error as e:
            common.message("{}\n{}".format(node.path(), e.instanceMessage()), error=True)


def print_types():
    for node in common.selected():
        print("{}: {}".format(node.name(), node.type().name()))


def print_positions():
    for node in common.selected():
        print("{}: {}".format(node.name(), tuple(node.position())))


def print_count():
    print("選択中のノード数: {}".format(len(hou.selectedNodes())))
