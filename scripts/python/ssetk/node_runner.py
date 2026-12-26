# -*- coding: utf-8 -*-
"""
Node Runner: /obj のノードをPythonのコードとして保存し、別のシーンで作り直す。

保存先は、Houdiniの設定フォルダの pydump。保存と読み込みのたびに別のフォルダも選べる。

コードは Houdini の asCode で作る。asCode が書き出さないもの（ロックされたHDAの中の編集できる部分、
キーの外側の延長、オブジェクトの親子関係、ドットを通ったつながりの一部）は、ファイルの最後の node_runner に書いて補う。
保存するとき、シーンのロックは外さない。外して戻すと、古いSolverの中身が消えるため。
HDAのロックは、保存元でも読み込んだ先でも、保存したときの状態と同じになる。

HDA「SSE Node Runner」も、ここの処理を使う（save_one と load_chosen）。
"""
import ast
import contextlib
import os
import re

import hou

TITLE = "Node Runner"


def default_folder():
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"), "pydump")


# ---- 保存と読み込みの両方で使うもの ----

@contextlib.contextmanager
def _without_cooking():
    """シーンの計算を止めておく。式の入ったパラメータは、読むだけで、式が見ている形状まで計算される。"""
    def change(to):
        with hou.undos.disabler():      # 残すと、読み込みを取り消すのに Ctrl+Z が2回いる
            hou.setUpdateMode(to)

    mode = hou.updateModeSetting()
    change(hou.updateMode.Manual)
    try:
        yield
    finally:
        change(mode)


def _is_editable(node):
    return not node.isInsideLockedHDA() or node.isEditableInsideLockedHDA()


def _outside(parm):
    """キーの外側の延長（繰り返しなど）。前と後ろの順。"""
    # キーがないときに聞くと、エラーになる。
    return [parm.keyframeExtrapolation(before).name() for before in (True, False)] if parm.keyframes() else []


def _set_outside(parm, outside):
    """キーの外側の延長を戻す。"""
    locked = parm.isLocked()
    parm.lock(False)
    try:
        for before, name in zip((True, False), outside):
            parm.setKeyframeExtrapolation(before, getattr(hou.parmExtrapolate, name))
    finally:
        parm.lock(locked)


def _source(wire):
    """つながっている元と、その出力の番号。ドットは作り直さないので、たどって先を返す。"""
    item, output = wire.inputItem(), wire.inputItemOutputIndex()
    while isinstance(item, hou.NetworkDot):
        item, output = item.inputItem(), item.inputItemOutputIndex()
    return item, output


def _wire_data(wire):
    """つながりを、コードに書ける形にする。"""
    item, output = _source(wire)
    if isinstance(item, hou.SubnetIndirectInput):
        return [wire.inputIndex(), ["input", item.number()], output]
    return [wire.inputIndex(), ["node", item.name()] if item is not None else None, output]


def _connect(node, wires):
    for index, source, output in wires:
        if not source:
            continue
        kind, value = source
        network = node.parent()
        if kind == "input":
            item = network.indirectInputs()[value]
        else:
            item = network.node(value) if kind == "node" else None
        if item is not None:
            node.setInput(index, item, output)


def _is_cut(wire):
    """asCode が書き出さないつながりか。サブネットの入力口から、ドットを通ったもの。"""
    return isinstance(wire.inputItem(), hou.NetworkDot) and isinstance(_source(wire)[0], hou.SubnetIndirectInput)


# ---- 保存 ----

def _is_entry(node):
    """ロックされたHDAの中で、編集できる部分の入口か（Solverの d/s など）。"""
    if not node.isInsideLockedHDA() or not node.isEditableInsideLockedHDA():
        return False
    parent = node.parent()
    return parent.isLockedHDA() or not parent.isEditableInsideLockedHDA()


def _entry_data(root, entry):
    """入口のノードの設定と、その中身。入口のノード自体は、HDAが最初から持っている。"""
    settings = entry.asCode(brief=False, recurse=False, save_creation_commands=False)
    settings = settings.partition("\n# Code to establish connections for ")[0]
    settings = settings.replace('hou.node("{}")'.format(entry.path()), "hou_node")
    if entry.isLockedHDA() or not entry.isNetwork():
        return [root.relativePathTo(entry), settings, [], []]
    items = entry.networkBoxes() + entry.stickyNotes()
    codes = [item.asCode() for item in items]
    codes += [child.asCode(brief=False, recurse=True) for child in entry.children()]
    wires = [[child.name()] + _wire_data(wire) for child in entry.children() for wire in child.inputConnections()]
    return [root.relativePathTo(entry), settings, codes, wires]


MULTIPARMS = (hou.folderType.MultiparmBlock, hou.folderType.ScrollingMultiparmBlock, hou.folderType.TabbedMultiparmBlock)


def _fill_multiparms(node):
    """数が式で決まる繰り返しパラメータの欄を、作らせる。

    Houdiniは、数が読まれるまで欄を作らない。そのまま asCode を使うと、欄の中の式が抜ける。
    """
    done = set()
    while True:     # 欄の中に、別の繰り返しがあることもある
        found = [parm for parm in node.parms() if parm.name() not in done
                 and isinstance(parm.parmTemplate(), hou.FolderParmTemplate)
                 and parm.parmTemplate().folderType() in MULTIPARMS]
        if not found:
            return
        for parm in found:
            done.add(parm.name())
            try:
                parm.eval()
            except hou.Error:       # 式が壊れている
                pass

def _extras(root):
    """asCode が書き出さないもの。asCode より先に呼ぶ。"""
    nodes = [node for node in (root,) + tuple(root.allSubChildren()) if _is_editable(node)]
    for node in nodes:
        _fill_multiparms(node)
    outside = []
    for node in nodes:
        for parm in node.parms():
            names = _outside(parm)
            if any(name != "Extend" for name in names):
                outside.append([root.relativePathTo(node), parm.name(), names])
    return {
        "name": root.name(),
        "editable": [_entry_data(root, node) for node in nodes if _is_entry(node)],
        "outside": outside,
        # 1本でも切れるノードは、全部つなぎ直す。Mergeなどで、残りの入力の番号が詰まるため
        "dots": [[root.relativePathTo(node), [_wire_data(wire) for wire in node.inputConnections()]]
                 for node in nodes if node != root and any(_is_cut(wire) for wire in node.inputConnections())],
        "inputs": [[wire.inputIndex(), wire.inputNode().name(), wire.outputIndex()]
                   for wire in root.inputConnections() if wire.inputNode()],
        "locked": [root.relativePathTo(node) for node in nodes
                   if isinstance(node, hou.SopNode) and node.isHardLocked()],
    }


@_without_cooking()
def save(nodes, folder, replace=True):
    """nodes を folder に保存し、移らないものの一覧を返す。replace なら、前に保存した .py を全部消す。"""
    codes, skipped = [], []
    for node in nodes:
        extras = _extras(node)
        codes.append((node.name(), "{}\n\n# asCode が書き出さないもの\nnode_runner = {!r}\n".format(
            node.asCode(brief=False, recurse=True), extras)))
        skipped += _locked_text(node, extras)
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder) if replace else []:
        if name.endswith(".py"):
            os.remove(os.path.join(folder, name))
    for name, code in codes:
        with open(os.path.join(folder, name + ".py"), "w", encoding="utf-8") as f:
            f.write(code)
    return skipped


def _locked_text(root, extras):
    return ["ロックしたジオメトリ（中身は空になります）: {}/{}".format(root.path(), path)
            for path in extras.get("locked", [])]


# ---- 読み込み ----

class _Missing:
    """作れなかったノードの代わり。何をしても何も起きないので、続きのコードをそのまま実行できる。"""

    def __init__(self, parent=None):
        self._parent = parent

    def parent(self):
        return self._parent

    def __getattr__(self, name):
        return self

    def __call__(self, *args, **kwargs):
        return self

    def __getitem__(self, index):
        return self

    def __len__(self):
        return 0


REDIRECTED = {("hou_parent", "createNode"), ("hou_parent", "node"), ("hou_node", "parm"), ("hou_node", "parmTuple")}


def _redirect(tree):
    """ノードとパラメータを探す部分と作る部分を、_Runner の関数に置き換える。

    数万行になることがあるので、asCode が書く形（代入、呼び出し、if）だけをたどる。
    """
    if isinstance(tree, ast.If):
        for part in [tree.test] + tree.body:
            _redirect(part)
    elif isinstance(tree, (ast.Assign, ast.Expr)):
        call = tree.value
        _redirect(call)
        if isinstance(tree, ast.Assign) and isinstance(call, ast.Call) and getattr(call.func, "id", "") == "_node":
            call.func.id = "_node_or_missing"
    elif isinstance(tree, ast.Compare):
        _redirect(tree.left)
    elif isinstance(tree, ast.Call):
        for part in tree.args:
            _redirect(part)
        function = tree.func
        if isinstance(function, ast.Attribute):
            if (getattr(function.value, "id", ""), function.attr) in REDIRECTED:
                tree.args.insert(0, function.value)
                tree.func = ast.copy_location(ast.Name("_" + function.attr, ast.Load()), function)
            else:
                _redirect(function.value)

class _Runner:
    """保存したコードを実行する。1か所で失敗しても、残りを続ける。"""

    def __init__(self):
        self.created = {}       # (親のパス, 保存したときの名前): 作ったノード。名前が変わることがある
        self.problems = []

    def report(self, text):
        if text not in self.problems:
            self.problems.append(text)

    def run(self, code, parent, node=None):
        """code を実行し、使った変数を返す。"""
        names = {
            "hou": hou, "hou_parent": parent, "hou_node": node, "_createNode": self.create,
            "_node": self.find, "_node_or_missing": lambda *args: self.find(*args) or _Missing(args[0]),
            "_parm": lambda node, name: self.parm(node, "parm", name),
            "_parmTuple": lambda node, name: self.parm(node, "parmTuple", name)}

        def failed(error):
            current = names["hou_node"]
            if not isinstance(current, _Missing):
                self.report("設定できなかったもの: {} ({})".format(
                    current.path() if current else parent.path(), error))

        names["_failed"] = failed
        tree = ast.parse(code)
        handler = ast.parse("try: pass\nexcept Exception as _error: _failed(_error)").body[0].handlers
        for statement in tree.body:
            _redirect(statement)
        tree.body = [ast.copy_location(ast.Try([statement], handler, [], []), statement) for statement in tree.body]
        exec(compile(tree, TITLE, "exec"), names)
        return names

    def create(self, parent, kind, name, **options):
        if isinstance(parent, _Missing):
            return _Missing(parent)
        try:
            node = parent.createNode(kind, name, **options)
        except hou.Error:
            self.report("作れなかったノード: {}/{} ({})".format(parent.path().rstrip("/"), name, kind))
            node = _Missing(parent)
        self.created[parent.path(), name] = node
        return node

    def find(self, parent, name):
        if isinstance(parent, _Missing):
            return None
        node = self.created.get((parent.path(), name)) or parent.node(name)
        return None if isinstance(node, _Missing) else node

    def parm(self, node, kind, name):
        parm = getattr(node, kind)(name)
        if parm is None:
            self.report("このHoudiniにないパラメータ: {}/{}".format(node.path(), name))
        return parm or _Missing()

    def fill(self, entry, settings, codes, wires):
        """ロックされたHDAの中の、編集できる部分を作り直す。"""
        self.run(settings, entry.parent(), entry)
        if not codes and not wires and (entry.isLockedHDA() or not entry.isNetwork()):
            return
        # HDAが最初から入れているものを消す。残すと二重になる
        entry.deleteItems(entry.children() + entry.networkBoxes() + entry.stickyNotes() + entry.networkDots())
        for code in codes:
            self.run(code, entry)
        for name, *wire in wires:
            node = entry.node(name)
            if node is not None:
                _connect(node, [wire])

    def add_extras(self, root, extras):
        for path, settings, codes, wires in extras.get("editable", []):
            entry = root.node(path)
            if entry is not None and _is_editable(entry):
                self.fill(entry, settings, codes, wires)
        for path, wires in extras.get("dots", []):
            node = root.node(path)
            if node is not None and _is_editable(node):
                _connect(node, wires)
        for path, name, outside in extras.get("outside", []):
            node = root.node(path)
            parm = node.parm(name) if node is not None else None
            if parm is not None and parm.keyframes():
                _set_outside(parm, outside)
        for text in _locked_text(root, extras):
            self.report(text)


def _parent_of(code):
    """保存したときに、ノードがあった場所。"""
    found = re.search(r'^if locals\(\)\.get\("hou_parent"\) is None:\n    hou_parent = hou\.node\("(.+)"\)$', code, re.M)
    return found.group(1) if found else "/obj"


def load(folder):
    """folder のノードを全部作り、(作ったノード, 知らせる文) を返す。"""
    return load_files([os.path.join(folder, name) for name in sorted(os.listdir(folder)) if name.endswith(".py")])


@_without_cooking()
def load_files(paths):
    """保存したノードを、元と同じ場所に作り、(作ったノード, 知らせる文) を返す。"""
    runner = _Runner()
    before, inputs = {}, []
    with hou.undos.group(TITLE):
        for path in paths:
            name = os.path.basename(path)
            try:
                with open(path, encoding="utf-8") as f:
                    code = f.read()
                parent = hou.node(_parent_of(code))
                if parent is None:
                    runner.report("{}: 作る場所がありません ({})".format(name, _parent_of(code)))
                    continue
                before.setdefault(parent, set(parent.children()))
                extras = runner.run(code, parent).get("node_runner", {})      # 以前の版のファイルにはない
                root = runner.find(parent, extras.get("name", name[:-3]))
                if root is not None:
                    runner.add_extras(root, extras)
                    inputs += [[root] + wire for wire in extras.get("inputs", [])]
            except Exception as e:
                runner.report("{}: {}".format(name, e))
        for root, index, source, output in inputs:      # 親があとから作られることがある
            source = runner.created.get((root.parent().path(), source))
            if source is not None and not isinstance(source, _Missing):
                root.setInput(index, source, output)
    made = [node for parent, old in before.items() for node in parent.children() if node not in old]
    return made, runner.problems


# ---- 画面 ----
def _choose_folder(message, action):
    choice = hou.ui.displayMessage(
        message, buttons=(action, "フォルダを選んで" + action, "やめる"),
        default_choice=0, close_choice=2, title=TITLE)
    if choice == 0:
        return default_folder()
    if choice == 1:
        folder = hou.ui.selectFile(title="フォルダを選ぶ", file_type=hou.fileType.Directory)
        return hou.text.expandString(folder) if folder else None
    return None


def copy():
    nodes = [node for node in hou.selectedNodes() if node.parent() == hou.node("/obj")]
    if not nodes:
        hou.ui.displayMessage("/obj のノードを選んでください。", title=TITLE)
        return
    folder = _choose_folder(
        "{}個のノードを、中身も含めて保存します。\n"
        "保存先にある .py ファイルは消えます。".format(len(nodes)), "保存")
    if not folder:
        return
    if folder != default_folder():
        folder = os.path.join(folder, "pydump")     # 選んだフォルダのほかの .py を消さない
    _report_saved(nodes, folder, save(nodes, folder))


def _report_saved(nodes, folder, skipped):
    hou.ui.setStatusMessage("Node Runner: {}個のノードを保存しました。{}".format(len(nodes), folder))
    if skipped:
        hou.ui.displayMessage(
            "保存しました。\n\n移らないものがあります（{}件）。詳細を確認してください。".format(len(skipped)),
            details="\n".join(skipped), title=TITLE)


def paste():
    folder = _choose_folder(
        "保存したノードを /obj に作ります。\n"
        "Pythonのコードとして実行するので、自分で保存したものだけを読み込んでください。", "読み込み")
    if not folder:
        return
    if not os.path.isdir(folder) or not any(n.endswith(".py") for n in os.listdir(folder)):
        hou.ui.displayMessage("保存したノードがありません。\n{}".format(folder), title=TITLE)
        return
    _report_made(*load(folder))


def _report_made(nodes, problems):
    hou.ui.setStatusMessage("Node Runner: {}個のノードを作りました。".format(len(nodes)))
    if problems:
        hou.ui.displayMessage(
            "{}個のノードを作りました。\n\n移っていないものがあります（{}件）。詳細を確認してください。".format(
                len(nodes), len(problems)),
            details="\n".join(problems), severity=hou.severityType.Warning, title=TITLE)


def open_folder():
    folder = default_folder()
    if os.path.isdir(folder):
        hou.ui.showInFileBrowser(folder.replace("\\", "/") + "/")
    else:
        hou.ui.displayMessage("まだ何も保存していません。", title=TITLE)


# ---- HDA「SSE Node Runner」のボタン ----

def save_one(path, folder):
    """path のノードを folder に保存する。folder のほかの .py は残す。"""
    node = hou.node(path)
    if node is None or not folder:
        hou.ui.displayMessage("保存するノードと、保存先のフォルダを指定してください。", title=TITLE)
        return
    _report_saved([node], folder, save([node], folder, replace=False))


def load_chosen(folder):
    """ファイルを選んで読み込む。いくつでも選べる。"""
    from hutil.Qt import QtWidgets
    paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
        hou.qt.mainWindow(), "読み込む .py を選ぶ", folder, "Python files (*.py);;All files (*.*)")
    if paths:
        _report_made(*load_files(paths))
