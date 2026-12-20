# -*- coding: utf-8 -*-
"""ネットワークエディタの Shift+Tab で、SSE Toolkitのランチャーを開く。

Houdiniが読む nodegraphhooks.py は1つだけ。ほかのツールも使っている場合は、
README の「Shift+Tabで開かないとき」を参照。
"""
import traceback

from canvaseventtypes import KeyboardEvent
from hutil.Qt import QtCore


def createEventHandler(uievent, pending_actions):
    if (isinstance(uievent, KeyboardEvent) and uievent.eventtype == "keyhit"
            and uievent.key == "Shift+Tab"):
        try:
            from ssetk import launcher
            launcher.show()
            return None, True
        except Exception:
            traceback.print_exc()
    return None, False


def prewarm():
    """初回も待たずに開けるよう、先に作っておく。"""
    try:
        from ssetk import launcher
        launcher.prewarm()
    except Exception:
        traceback.print_exc()


QtCore.QTimer.singleShot(1000, prewarm)
