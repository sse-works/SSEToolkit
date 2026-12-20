# -*- coding: utf-8 -*-
"""ノードの右クリックメニュー (OPmenu.xml) から、各ツールを呼ぶ。"""
from ssetk import tools


def run(target, kwargs):
    """"モジュール.関数" を実行する。例: run("ssetk.renamer.run", kwargs)

    各ツールは選択ノードを対象にするので、
    右クリックしたノードが選択に入っていなければ、先に選択する。
    """
    node = kwargs["node"]
    if not node.isSelected():
        node.setCurrent(True, clear_all_selected=True)
    tools.resolve(target)()
