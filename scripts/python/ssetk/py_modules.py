# -*- coding: utf-8 -*-
"""
Pythonの追加モジュールを入れる、調べるツール。

モジュールは、Houdiniの設定フォルダの pythonX.Ylibs に入れる。
Houdiniの本体や、PCに入っている別のPythonは変更しない。
"""
import importlib.metadata
import importlib.util
import os
import subprocess
import sys

import hou

from ssetk import common


def python_exe():
    """Houdiniに付属するPython。"""
    version = "{}.{}".format(*sys.version_info[:2])
    for path in ("$HFS/python{}/python.exe".format(version.replace(".", "")),
                 "$HFS/python/bin/python" + version, "$HB/hython"):
        path = hou.text.expandString(path)
        if os.path.isfile(path):
            return path
    return "hython"


def target_folder():
    return hou.text.expandString("$HOUDINI_USER_PREF_DIR/python{}.{}libs".format(
        *sys.version_info[:2]))


def run_python(*args):
    """(成功したか, 出力) を返す。"""
    env = dict(os.environ, PYTHONPATH=target_folder(), PYTHONIOENCODING="utf-8")
    result = subprocess.run([python_exe()] + list(args), env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.returncode == 0, result.stdout.decode("utf-8", "replace").strip()


def install_args(module):
    return ("-m", "pip", "install", "--upgrade", "--target", target_folder(), module)


def _install(module, title):
    text = ("{} をインターネットからダウンロードして入れます。\n場所: {}\n\n"
            "終わるまで、Houdiniの操作はできません。").format(module, target_folder())
    if hou.ui.displayMessage(text, buttons=("インストール", "キャンセル"), default_choice=0,
                             close_choice=1, title=title) != 0:
        return
    ok, output = run_python(*install_args(module))
    print(output)
    if ok:
        common.message("{} を入れました。Houdiniを起動し直すと使えます。".format(module), title)
    else:
        common.message("インストールできませんでした。\n\n" + output[-1500:], title, True)


def install_pip():
    title = "Install PIP"
    ok, output = run_python("-m", "pip", "--version")
    if ok:
        common.message("PIPはすでに入っています。\n\n" + output, title)
        return
    ok, output = run_python("-m", "ensurepip", "--user")
    common.message("PIPを入れました。" if ok else output[-1500:], title, not ok)


def upgrade_pip():
    _install("pip", "Upgrade PIP")


def install_watchdog():
    _install("watchdog", "Install Watchdog")


def install_pyperclip():
    _install("pyperclip", "Install Pyperclip")


def list_modules():
    names = {"{}=={}".format(d.metadata["Name"], d.version)
             for d in importlib.metadata.distributions()}
    print("\n".join(sorted(names, key=str.lower)))


def is_installed(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def check_module():
    title = "Py Module Checker"
    button, name = hou.ui.readInput("Pythonモジュールの名前", buttons=("調べる", "キャンセル"),
                                    default_choice=0, close_choice=1, title=title)
    name = name.strip()
    if button == 0 and name:
        common.message("{} は{}".format(
            name, "入っています。" if is_installed(name) else "入っていません。"), title)


def fix_slashes():
    """クリップボードの \\ を / に置き換える。"""
    text = common.clipboard().text()
    common.clipboard().setText(text.replace("\\", "/"))
