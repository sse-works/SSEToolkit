# -*- coding: utf-8 -*-
"""Houdiniの画面が準備できたら、SSE ToolkitのHotkeysを割り当てる。"""
import traceback

try:
    from ssetk import hotkeys
    hotkeys.startup()
except Exception:
    traceback.print_exc()