# -*- coding: utf-8 -*-
"""
ランチャー (launcher.py) に並ぶツールの一覧。

別のパッケージのツールも並べられる。パッケージの一番上に ssetk_tools.py を置き、次を書く:
    TOOLS = [(分類, アイコン名, 表示名, 説明, "モジュール.関数"), ...]
アイコン名が $ で始まるときは、画像ファイルのパスとして読む（自作のものは icons に入れる）。
HDAはHoudiniのTabメニューに出るので、ここには並べない。
"""
import importlib
import importlib.util
import traceback
from collections import namedtuple

import hou

Tool = namedtuple("Tool", "category icon label description target")


def resolve(target):
    """"モジュール.関数" から、実行できる関数を返す。"""
    parts = target.split(".")
    path = parts[0]
    obj = importlib.import_module(path)
    for name in parts[1:]:
        path += "." + name
        if not hasattr(obj, name):
            importlib.import_module(path)
        obj = getattr(obj, name)
    return obj


TOOLS = [
    # ---- Tools ----
    Tool("Tools", "NODEFLAGS_origin", "Attribute Origin",
         "アトリビュートを作ったノードを探し、クリックで移動する", "ssetk.attr_origin.show"),
    Tool("Tools", "COP2_rename", "Node Renamer",
         "選択ノードの名前を一括変更", "ssetk.renamer.run"),
    Tool("Tools", "$SSETK/icons/node_swapper.svg", "Node Swapper",
         "選択ノードや同じタイプのノードを、一覧から選んだタイプに差し替え", "ssetk.node_swapper.show"),
    Tool("Tools", "$SSETK/icons/element_splitter.svg", "Element Splitter",
         "グループやアトリビュートの値ごとに分離（blast→merge）", "ssetk.element_splitter.show"),
    Tool("Tools", "$SSETK/icons/node_designer.svg", "Node Designer",
         "選択ノード、同じタイプ、またはすべてのノードの、色と形を変更",
         "ssetk.node_designer.show"),
    Tool("Tools", "PLAYBAR_editable_keys", "Travel Playbar",
         "よく見るフレームを3つ入れておき、ボタンで移動",
         "ssetk.anim.travel_playbar"),
    Tool("Tools", "NODEFLAGS_hardlock", "Unlock all Hardlock",
         "選択ノードのHardlockを一括解除（子階層を含む）",
         "ssetk.node_tools.unlock_hard_locks"),
    Tool("Tools", "VOP_regex_replace", "Replace \\ with / in Clipboard",
         "クリップボードの \\ を / に置き換え",
         "ssetk.py_modules.fix_slashes"),
    Tool("Tools", "OBJ_lopimportcam", "Set Focus Rig",
         "選択したカメラのピントを合わせる目標のNullを作成",
         "ssetk.node_tools.create_focus_rig"),
    Tool("Tools", "COMMON_file", "Create File from Filecache",
         "選択したFile Cacheと同じファイルを読むFileノードを作成",
         "ssetk.node_tools.create_file_from_filecache"),
    Tool("Tools", "$SSETK/icons/f_converter.svg", "$F Converter",
         "$F を、オフセットやループの式に置き換え",
         "ssetk.frame_converter.show"),
    Tool("Tools", "LOP_sopimport", "Batch Import Obj",
         "フォルダの中の.objと.fbxをまとめて読み込み",
         "ssetk.scene_tools.import_objs"),
    Tool("Tools", "LOP_sopimport", "Batch Import FBX Archive",
         "フォルダの中の.fbxを、FBXアーカイブとしてまとめて読み込み（SideFX Labsが必要）",
         "ssetk.scene_tools.import_fbx_archives"),
    Tool("Tools", "NETVIEW_load_from_disk_badge", "Disable All Load from disk",
         "今のネットワークの中の、すべてのFile CacheのLoad from DiskをOFF",
         "ssetk.node_tools.disable_load_from_disk"),
    # ---- Network View ----
    Tool("Network View", "$SSETK/icons/sticky_note_pad.svg", "Sticky Note Pad",
         "選択したノードのそばに付箋を作る、選択した付箋を直す（$OSなどの変数も使える）",
         "ssetk.sticky_note_pad.show"),
    Tool("Network View", "BUTTONS_network_sticky", "Parms on Sticky",
         "選択ノードの、初期値から変えたパラメータをSticky Noteに書き出す",
         "ssetk.parms_on_sticky.run"),
    Tool("Network View", "BUTTONS_spreadsheet", "G.S.S. in Floating Window",
         "別ウィンドウでジオメトリスプレッドシートを開く",
         "ssetk.viewport.open_spreadsheet"),
    Tool("Network View", "BUTTONS_capture", "Screenshot to NetworkView",
         "ビューポートの画像をネットワークエディタに貼り付け",
         "ssetk.viewport.screenshot_to_network"),
    Tool("Network View", "BUTTONS_network_sticky", "Create Big Sticky",
         "大きな付箋を作成（選択したノードの上に作成される）",
         "ssetk.viewport.create_big_sticky"),
    Tool("Network View", "BUTTONS_network_overview", "Open Network View (OBJ)",
         "フローティングウインドウでOBJネットワークビューを開く",
         "ssetk.viewport.open_obj_network"),
    Tool("Network View", "BUTTONS_network_overview", "Open Network View (ROP)",
         "フローティングウインドウでROPネットワークビューを開く",
         "ssetk.viewport.open_rop_network"),
    Tool("Network View", "DATATYPES_node_list", "Select Stream",
         "選択ノードにつながる、上流と下流のノードをすべて選択",
         "ssetk.node_tools.select_stream"),
    Tool("Network View", "DATATYPES_node_list", "Select Downstream",
         "下流のノードをすべて選択",
         "ssetk.node_tools.select_downstream"),
    Tool("Network View", "DATATYPES_node_list", "Select Upstream",
         "上流のノードをすべて選択",
         "ssetk.node_tools.select_upstream"),
    Tool("Network View", "COP2_fetch", "Paste as Fetches",
         "コピーしたノードをFetchとして貼り付け",
         "ssetk.node_tools.paste_as_fetches"),
    Tool("Network View", "SOP_object_merge", "Paste as Obj. Merges",
         "コピーしたノードをObject Mergeとして貼り付け",
         "ssetk.node_tools.paste_as_object_merges"),
    Tool("Network View", "SOP_object_merge", "Ref with Obj Merge",
         "選択ノードを参照するObject Mergeを作成",
         "ssetk.node_tools.reference_with_object_merge"),
    # ---- Viewport ----
    Tool("Viewport", "TOOLS_flipbook", "Easy Flipbook",
         "Flipbookをmp4で保存し、メモと変更パラメータを記録（FFmpegが必要）",
         "ssetk.easy_flipbook.run"),
    Tool("Viewport", "NETVIEW_render_flag", "Viewportshot",
         "ビューポートのスクリーンショットを取得",
         "ssetk.viewport.save_screenshot"),
    Tool("Viewport", "TOOLS_view_mode_camera", "Select Cam from Button",
         "ボタンからカメラを選択",
         "ssetk.viewport.camera_buttons"),
    Tool("Viewport", "TOOLS_view_mode_camera", "Select Cam from List",
         "リストからカメラを選択",
         "ssetk.viewport.camera_list"),
    Tool("Viewport", "BUTTONS_displayoptions", "Quick Display Options",
         "パーティクル、法線、テクスチャなどの表示の設定",
         "ssetk.viewport.display_options"),
    Tool("Viewport", "VIEW_display_background", "Change BG Color",
         "ビューポートの背景の明暗を切り替え",
         "ssetk.viewport.toggle_background"),
    Tool("Viewport", "ROP_mantra", "Open Render View",
         "選択したROPノードをRender Viewでレンダリング",
         "ssetk.viewport.open_render_view"),
    # ---- Scene ----
    Tool("Scene", "$SSETK/icons/scene_routine.svg", "Scene Routine",
         "作業場所（ボックス、ノード、フレーム範囲）を、プリセットから整える",
         "ssetk.scene_routine.show"),
    Tool("Scene", "DESKTOP_hip", "Reload Scene (No Save)",
         "シーン再読み込み（保存なし）",
         "ssetk.scene_tools.reload_scene"),
    Tool("Scene", "ENGINE_save_to_hip", "Self Backup",
         "保存済みのシーンを、backup_selfフォルダにコピー",
         "ssetk.scene_tools.backup_scene"),
    Tool("Scene", "OBJ_null", "Create RS Matte Parm Nulls",
         "Redshiftのマット設定用のNullを作成",
         "ssetk.node_tools.create_matte_nulls"),
    Tool("Scene", "NETVIEW_hda_unlocked_badge", "Unlock All SSE HDA",
         "シーンの中のすべてのSSEのHDAを、編集できる状態にする",
         "ssetk.node_tools.unlock_all_sse"),
    Tool("Scene", "TOP_attributereduce", "Extract from Other HIP",
         "別のhipからノードを読み込み",
         "ssetk.scene_tools.extract_from_hip"),
    Tool("Scene", "$SSETK/icons/node_runner_copy.svg", "Node Runner Copy It",
         "選択した /obj のノードをPythonのコードとして保存", "ssetk.node_runner.copy"),
    Tool("Scene", "$SSETK/icons/node_runner_paste.svg", "Node Runner Paste It",
         "保存したノードを今のシーンに作る", "ssetk.node_runner.paste"),
    Tool("Scene", "$SSETK/icons/node_runner_folder.svg", "Node Runner Open Pydump",
         "Node Runnerの保存フォルダを開く", "ssetk.node_runner.open_folder"),
    # ---- Open Folder ----
    Tool("Open Folder", "DESKTOP_hip", "Open Current Hip Folder",
         "HIPフォルダを開く",
         "ssetk.folders.open_hip"),
    Tool("Open Folder", "BUTTONS_copy", "Copy Hip Dir to Clipboard",
         "HIPディレクトリをクリップボードにコピー",
         "ssetk.folders.copy_hip"),
    Tool("Open Folder", "LOP_filecache", "Open Current Cache Folder",
         "現在のキャッシュフォルダを開く",
         "ssetk.folders.open_cache"),
    Tool("Open Folder", "BUTTONS_folder", "Open Folder from Nodes",
         "選択ノードからフォルダを開く",
         "ssetk.folders.open_from_nodes"),
    Tool("Open Folder", "SHELF_asset_library", "Open SSE Toolkit Folder",
         "SSE Toolkitのフォルダを開く",
         "ssetk.folders.open_toolkit"),
    Tool("Open Folder", "SHELF_asset_library", "Open SSE Toolkit json",
         "SSE Toolkitを読み込む設定ファイル（json）を開く",
         "ssetk.folders.open_package_json"),
    Tool("Open Folder", "DESKTOP_drive", "Open Pref Folder",
         "Prefフォルダを開く",
         "ssetk.folders.open_pref"),
    Tool("Open Folder", "DESKTOP_drive", "Open env in Pref Folder",
         "Prefフォルダ内のenvを開く",
         "ssetk.folders.open_env"),
    Tool("Open Folder", "IMAGE_home", "Open Home Directory",
         "ホームディレクトリを開く",
         "ssetk.folders.open_home"),
    Tool("Open Folder", "DATATYPES_bundle", "Create Project Folder (HIP)",
         "HIPの1つ上の階層にプロジェクト用フォルダを作成",
         "ssetk.folders.create_next_to_hip"),
    Tool("Open Folder", "DATATYPES_bundle", "Create Project Folder (Select)",
         "選択したフォルダにhoudiniフォルダ一式を作成",
         "ssetk.folders.create_in_selected"),
    # ---- Info ----
    Tool("Info", "DESKTOP_hip", "Whats hip?",
         "HIP情報を表示",
         "ssetk.info.hip_info"),
    Tool("Info", "LOP_assetreference", "Who Misses Me?",
         "選択ノードを参照しているパラメータを表示",
         "ssetk.info.who_misses_me"),
    Tool("Info", "PANETYPES_channel_list", "View Parms of Selected Node",
         "選択ノードのパラメータを表示",
         "ssetk.info.view_parms"),
    Tool("Info", "BUTTONS_calc", "Calc Caching Time",
         "キャッシュの最初と最後のファイルの更新日時の差を、コメントに書く",
         "ssetk.info.caching_time"),
    Tool("Info", "BUTTONS_calc", "Calc Render Time",
         "レンダー画像の最初と最後のファイルの更新日時の差を、コメントに書く",
         "ssetk.info.render_time"),
    Tool("Info", "IMAGE_diff_split_h", "Parameter Diff",
         "パラメータの違いを見るツールを開く（SideFX Labsが必要）",
         "ssetk.info.parameter_diff"),
    # ---- Manip ----
    Tool("Manip", "BUTTONS_reload", "Toggle Update",
         "Auto UpdateとManualを切り替え",
         "ssetk.viewport.toggle_update"),
    Tool("Manip", "BUTTONS_search", "Non-Default Param",
         "パラメータエディタを、初期値から変えたものだけの表示に切り替え",
         "ssetk.info.toggle_non_default"),
    Tool("Manip", "MISC_connection", "Quick Node Connector",
         "最後に選択したノードの入力へ、それより前に選択したノードを順につなぐ",
         "ssetk.node_tools.connect_to_last"),
    Tool("Manip", "SHELF_matchtransform", "Match Obj Position",
         "最初に選択したオブジェクトの位置へ、続けて選択したオブジェクトを移動",
         "ssetk.node_tools.match_position"),
    Tool("Manip", "ENGINE_reset", "Labs Reset Viewport",
         "ビューポートの表示をリセット（SideFX Labsが必要）",
         "ssetk.viewport.reset_viewport"),
    Tool("Manip", "LOP_autoselectlod", "Isolate Selection",
         "/obj の選択オブジェクトだけを表示。もう一度実行すると元に戻る",
         "ssetk.node_tools.isolate_selection"),
    Tool("Manip", "OBJ_null", "Create Null",
         "選択したノードの下に OUT_ のNullを作成",
         "ssetk.node_tools.create_null"),
    # ---- Anim Editor ----
    Tool("Anim Editor", "CHANNELS_multi_graph_0", "Scope All on AniEditor",
         "選択ノードのキーを打ったチャンネルを、すべてアニメーションエディタに表示",
         "ssetk.anim.scope_all"),
    Tool("Anim Editor", "CHANNELS_multi_graph_0", "Move Keys to $FSTART",
         "最初のキーが再生範囲の先頭に来るよう、キーをまとめてずらす",
         "ssetk.anim.move_keys_to_start"),
    # ---- Dev ----
    Tool("Dev", "DATATYPES_unknown", "Get Node Type",
         "選択ノードのノードタイプをコンソールへ表示",
         "ssetk.node_tools.print_types"),
    Tool("Dev", "DATATYPES_unknown", "Get Node Pos",
         "選択ノードの位置情報をコンソールへ表示",
         "ssetk.node_tools.print_positions"),
    Tool("Dev", "SOP_enumerate", "Get Num of Nodes",
         "選択ノードの総数をコンソールへ表示",
         "ssetk.node_tools.print_count"),
    Tool("Dev", "BUTTONS_chooser_image_color", "Pick Node Color",
         "カラーピッカーで選択ノードの色を変更",
         "ssetk.node_designer.pick_color"),
    Tool("Dev", "MISC_color_library", "Reset Node Color",
         "ノードの色をリセット",
         "ssetk.node_designer.reset_selected_colors"),
    Tool("Dev", "NETVIEW_shape_palette", "Reset Node Shape",
         "ノード形状をリセット",
         "ssetk.node_designer.reset_selected_shapes"),
    Tool("Dev", "BUTTONS_jump_to_line", "HDA to Subnet",
         "HDAをサブネットに置き換え",
         "ssetk.node_tools.hda_to_subnet"),
    Tool("Dev", "MISC_python", "Add Script Block",
         "選択ノードに、Pythonを書く欄と実行ボタンを追加",
         "ssetk.node_tools.add_script_block"),
    Tool("Dev", "MISC_python_official", "Open Python Panel",
         "Pythonパネルを開く",
         "ssetk.viewport.open_python_panel"),
    Tool("Dev", "MISC_python", "Force Cook",
         "選択ノードを強制的に計算し直す",
         "ssetk.node_tools.force_cook"),
    # ---- Install ----
    Tool("Install", "PANETYPES_python_shell", "Install PIP",
         "PIP（Pythonの追加モジュールを入れる道具）が入っているか確認し、なければ入れる",
         "ssetk.py_modules.install_pip"),
    Tool("Install", "PANETYPES_python_shell", "Upgrade PIP",
         "PIPを新しくする",
         "ssetk.py_modules.upgrade_pip"),
    Tool("Install", "PANETYPES_python_shell", "Install Watchdog",
         "Watchdog（フォルダの変化を見張るモジュール）を入れる",
         "ssetk.py_modules.install_watchdog"),
    Tool("Install", "PANETYPES_python_shell", "Install Pyperclip",
         "pyperclip（クリップボードを操作するモジュール）を入れる",
         "ssetk.py_modules.install_pyperclip"),
    Tool("Install", "MISC_python_official", "Py Module List",
         "入っているPythonモジュールとバージョンをコンソールに表示",
         "ssetk.py_modules.list_modules"),
    Tool("Install", "BUTTONS_search_and_replace", "Py Module Checker",
         "Pythonモジュールが入っているか調べる",
         "ssetk.py_modules.check_module"),
]

CATEGORIES = []
# 左側の分類のアイコン。ここにない分類は、その中の最初のツールのアイコンを使う
CATEGORY_ICONS = {
    "Tools": "BUTTONS_gear",
    "Network View": "PANETYPES_network",
    "Viewport": "PANETYPES_viewer_3D",
    "Scene": "DESKTOP_hip",
    "Open Folder": "BUTTONS_folder",
    "Info": "STATUS_info",
    "Manip": "TOOLS_handles",
    "Anim Editor": "PANETYPES_channels_graph",
    "Dev": "MISC_python",
    "Install": "BUTTONS_download",
}


def _add(tools):
    """一覧の後ろに足す。同じ名前があれば、先にあるほうを残す。"""
    labels = {t.label for t in TOOLS}
    for tool in tools:
        if tool.label not in labels:
            labels.add(tool.label)
            TOOLS.append(tool)


def _load_extensions():
    try:
        files = hou.findFiles("ssetk_tools.py")
    except hou.OperationFailed:
        return
    for i, path in enumerate(files):
        try:
            spec = importlib.util.spec_from_file_location("ssetk_tools_%d" % i, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _add([Tool(*item) for item in getattr(module, "TOOLS", [])])
        except Exception:       # 1つ壊れていても、ほかのツールは使えるようにする
            print("SSE Toolkit: {} を読み込めませんでした。".format(path))
            traceback.print_exc()


_load_extensions()
for _tool in TOOLS:
    if _tool.category not in CATEGORIES:
        CATEGORIES.append(_tool.category)
        CATEGORY_ICONS.setdefault(_tool.category, _tool.icon)
