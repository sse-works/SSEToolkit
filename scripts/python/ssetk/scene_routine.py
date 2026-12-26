# -*- coding: utf-8 -*-
"""
Scene Routine

作業場所（/obj のネットワークボックスとノード、フレーム範囲）を、プリセットから整える。
すでにあるものは作らず、足りないものだけを作る。ノードのパラメータと接続は扱わない。
"""
import collections
import json
import os

import hou
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, style

TITLE = "Scene Routine"
BAR = (9.318, 0.3)
BASIC = {
    "name": "基本",
    "frames": {"range": [951, 1240], "playback": [1001, 1240]},
    "boxes": [
        {"label": "Camera", "pos": [5.0, 2.737], "size": BAR, "color": [0.29, 0.44, 0.60]},
        {"label": "Light", "pos": [5.0, -0.211], "size": BAR, "color": [0.93, 0.68, 0.25]},
        {"label": "Import-Asset", "pos": [5.0, -3.418], "size": BAR, "color": [0.55, 0.58, 0.62]},
        {"label": "Shader", "pos": [5.0, -6.537], "size": BAR, "color": [0.64, 0.42, 0.62]},
        {"label": "Work", "pos": [16.876, 2.737], "size": BAR, "color": [0.36, 0.62, 0.42]},
        {"label": "Render", "pos": [16.876, -3.418], "size": BAR, "color": [0.80, 0.38, 0.33]},
    ],
    "nodes": [
        {"name": "work", "type": "geo", "pos": [17.67, 1.86]},
        {"name": "rop", "type": "ropnet", "pos": [17.67, -4.3]},
        {"name": "mat", "type": "matnet", "pos": [5.67, -7.4]},
    ],
}

# frames: 範囲を変えるか、boxes と nodes: 作るものの番号、existing: すでにあるものの名前、
# missing: このHoudiniにないノードタイプ
Plan = collections.namedtuple("Plan", "frames boxes nodes existing missing")


# ----------------------------------------------------------------------
# プリセットの保存
# ----------------------------------------------------------------------
def _pref(name):
    return os.path.join(hou.text.expandString("$HOUDINI_USER_PREF_DIR"), name)


def presets_path():
    return _pref("ssetk_scene_presets.json")


def _numbers(values, count):
    values = [float(v) for v in values]
    if len(values) != count:
        raise ValueError("数値の個数が違います")
    return values


def _parent_index(item, count):
    index = item.get("box")
    return index if isinstance(index, int) and 0 <= index < count else None


def clean_preset(data, name=None):
    """ファイルから読んだプリセットを確かめ、足りない項目を補う。"""
    try:
        boxes, nodes = data["boxes"], data["nodes"]
        return {
            "name": str(name or data["name"]),
            "frames": {key: _numbers(data["frames"][key], 2) for key in ("range", "playback")},
            "boxes": [{"label": str(b["label"]), "pos": _numbers(b["pos"], 2),
                       "size": _numbers(b["size"], 2), "color": _numbers(b["color"], 3),
                       "auto_fit": bool(b.get("auto_fit", True)),
                       "box": _parent_index(b, len(boxes))} for b in boxes],
            "nodes": [{"name": str(n["name"]), "type": str(n["type"]),
                       "pos": _numbers(n["pos"], 2),
                       "box": _parent_index(n, len(boxes))} for n in nodes],
        }
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError("プリセットの形が違います: {!r}".format(e))


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load():
    """(自分のプリセットの一覧, 最後に使った名前) を返す。読めなければ OSError か ValueError。"""
    if os.path.isfile(presets_path()):
        data = _read(presets_path())
        if not isinstance(data, dict) or not isinstance(data.get("presets"), list):
            raise ValueError("プリセットの形が違います")
        return [clean_preset(p) for p in data["presets"]], data.get("last")
    # 前の版の、1つだけのプリセット（元のファイルは変えない）
    old = _pref("ssetk_scene_routine.json")
    if os.path.isfile(old):
        return [clean_preset(_read(old), "前のプリセット")], None
    return [], None


def save(presets, last):
    """途中で失敗しても前のファイルが残るよう、別名で書いてから置き換える。"""
    path = presets_path()
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"last": last, "presets": presets}, f, ensure_ascii=False, indent=2)
    os.replace(path + ".tmp", path)


# ----------------------------------------------------------------------
# シーンの読み取り
# ----------------------------------------------------------------------
def _round(values):
    return [round(v, 3) for v in values]


def current_frames():
    return {"range": [float(f) for f in hou.playbar.frameRange()],
            "playback": [float(f) for f in hou.playbar.playbackRange()]}


def targets():
    """保存するボックスとノード。/obj で選んだもの、なければ /obj の全部。"""
    obj = hou.node("/obj")
    boxes, nodes = obj.networkBoxes(), obj.children()
    picked = [b for b in boxes if b.isSelected()], [n for n in nodes if n.isSelected()]
    return picked if any(picked) else (list(boxes), list(nodes))


def capture(name, boxes, nodes):
    """ボックスとノードとフレーム範囲を、プリセットにする。"""
    index = {b.name(): i for i, b in enumerate(boxes)}

    def parent(item):
        box = item.parentNetworkBox()
        return index.get(box.name()) if box is not None else None

    # 最小化したボックスは、大きさと中のノードの位置が変わっているので、読む間だけ開く
    closed = [b for b in hou.node("/obj").networkBoxes() if b.isMinimized()]
    with hou.undos.disabler():
        try:
            for box in closed:
                box.setMinimized(False)
            return {
                "name": name,
                "frames": current_frames(),
                "boxes": [{"label": b.comment(), "pos": _round(b.position()),
                           "size": _round(b.size()), "color": _round(b.color().rgb()),
                           "auto_fit": b.autoFit(), "box": parent(b)} for b in boxes],
                "nodes": [{"name": n.name(), "type": n.type().name(),
                           "pos": _round(n.position()), "box": parent(n)} for n in nodes],
            }
        finally:
            for box in reversed(closed):
                box.setMinimized(True)


# ----------------------------------------------------------------------
# 作成
# ----------------------------------------------------------------------
def _box_key(label, position):
    """同じボックスかどうかの目印。題名がなければ、位置で見分ける。"""
    return label or tuple(round(v, 1) for v in position)


def make_plan(preset, frames=True, boxes=True, nodes=True):
    """何を作るかを、作る前に調べる。"""
    obj = hou.node("/obj")
    new_boxes, new_nodes, existing, missing = [], [], [], []
    if boxes:
        left = collections.Counter(_box_key(b.comment(), b.position()) for b in obj.networkBoxes())
        for i, box in enumerate(preset["boxes"]):
            key = _box_key(box["label"], box["pos"])
            if left[key]:
                left[key] -= 1
                existing.append(box["label"] or "（題名のないボックス）")
            else:
                new_boxes.append(i)
    if nodes:
        for i, node in enumerate(preset["nodes"]):
            if obj.node(node["name"]) is not None:
                existing.append(node["name"])
            elif hou.nodeType(obj.childTypeCategory(), node["type"]) is None:
                missing.append(node["type"])
            else:
                new_nodes.append(i)
    return Plan(frames and preset["frames"] != current_frames(),
                new_boxes, new_nodes, existing, missing)


def create(preset, plan):
    """planのとおりに作り、(作ったボックス, 作ったノード, 作れなかったノードの名前) を返す。"""
    obj = hou.node("/obj")
    boxes, nodes, failed = {}, {}, []
    with hou.undos.group(TITLE):
        if plan.frames:     # フレーム範囲だけは、Houdiniの仕様で取り消せない
            hou.playbar.setFrameRange(*preset["frames"]["range"])
            hou.playbar.setPlaybackRange(*preset["frames"]["playback"])
            start, end = preset["frames"]["playback"]
            if not start <= hou.frame() <= end:     # 範囲の外に残ると、再生の位置が分からない
                hou.setFrame(start)
        for i in plan.boxes:
            item = preset["boxes"][i]
            box = boxes[i] = obj.createNetworkBox()
            box.setAutoFit(False)       # 中身を入れる間に、大きさが変わらないようにする
            box.setComment(item["label"])
            box.setPosition(hou.Vector2(item["pos"]))
            box.setSize(hou.Vector2(item["size"]))
            box.setColor(hou.Color(item["color"]))
        for i in plan.nodes:
            item = preset["nodes"][i]
            try:
                nodes[i] = obj.createNode(item["type"], item["name"], exact_type_name=True)
            except hou.Error:
                failed.append(item["name"])
                continue
            nodes[i].setPosition(hou.Vector2(item["pos"]))
        for made, items in ((nodes, preset["nodes"]), (boxes, preset["boxes"])):
            for i, item in made.items():
                if items[i].get("box") in boxes:
                    boxes[items[i]["box"]].addItem(item)
        for i, box in boxes.items():
            box.setAutoFit(preset["boxes"][i].get("auto_fit", True))
    return list(boxes.values()), list(nodes.values()), failed


def frame_items(items):
    """作ったものが全部見えるように、ネットワークエディタの表示を合わせる。"""
    editors = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor]
    if not items or not editors:
        return
    obj = hou.node("/obj")
    shown = [e for e in editors if e.isCurrentTab()] or editors
    editor = next((e for e in shown if e.pwd() == obj), shown[0])
    if editor.pwd() != obj:
        editor.setPwd(obj)
    bounds = hou.BoundingRect()
    for item in items:
        bounds.enlargeToContain(item.position())
        bounds.enlargeToContain(item.position() + item.size())
    bounds.expand(hou.Vector2(1.5, 1.5))
    editor.setVisibleBounds(bounds, 0.2, 100.0)


# ----------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------
def _range_text(values):
    return "–".join("{:g}".format(v) for v in values)


def _names(names, limit=5):
    text = "、".join(names[:limit])
    return text + " ほか{}個".format(len(names) - limit) if len(names) > limit else text


class Preview(QtWidgets.QWidget):
    """ボックスとノードの配置図。すでにあるものは薄く描く。"""

    def __init__(self):
        super(Preview, self).__init__()
        self.preset, self.plan = None, None
        self.show_boxes = self.show_nodes = True
        self.setMinimumSize(style.px(300), style.px(200))

    def set_content(self, preset, plan, boxes, nodes):
        self.preset, self.plan = preset, plan
        self.show_boxes, self.show_nodes = boxes, nodes
        self.update()

    def _placer(self):
        """ネットワークの座標を画面の座標にする関数と、拡大率を返す。"""
        corners = []
        for box in self.preset["boxes"]:
            (x, y), (w, h) = box["pos"], box["size"]
            corners += [(x, y), (x + w, y + h)]
        for node in self.preset["nodes"]:       # 名前は右に出るので、横を広めに見込む
            x, y = node["pos"]
            corners += [(x, y), (x + 4.0, y + 0.3)]
        if not corners:
            return None, 0
        xs, ys = zip(*corners)
        margin = style.px(20)
        width, height = max(xs) - min(xs), max(ys) - min(ys)
        scale = min((self.width() - margin * 2) / max(width, 1.0),
                    (self.height() - margin * 2) / max(height, 1.0), style.px(40))
        left = (self.width() - width * scale) / 2.0
        top = (self.height() - height * scale) / 2.0
        return (lambda x, y: QtCore.QPointF(left + (x - min(xs)) * scale,
                                            top + (max(ys) - y) * scale)), scale

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QColor("#3A3A3A"))
        painter.setBrush(QtGui.QColor("#232323"))
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        place, scale = self._placer() if self.preset else (None, 0)
        if place is None:
            painter.setPen(QtGui.QColor("#7E7E7E"))
            painter.drawText(self.rect(), int(QtCore.Qt.AlignCenter), "ボックスとノードはありません")
            return
        if self.show_boxes:
            boxes = list(enumerate(self.preset["boxes"]))
            # 大きいものから描き、入れ子の中のボックスが隠れないようにする
            for i, box in sorted(boxes, key=lambda b: -b[1]["size"][0] * b[1]["size"][1]):
                painter.setOpacity(1.0 if i in self.plan.boxes else 0.3)
                self._paint_box(painter, box, place, scale)
        if self.show_nodes:
            for i, node in enumerate(self.preset["nodes"]):
                painter.setOpacity(1.0 if i in self.plan.nodes else 0.3)
                self._paint_node(painter, node, place, scale)

    def _paint_box(self, painter, box, place, scale):
        (x, y), (w, h) = box["pos"], box["size"]
        bar = painter.fontMetrics().height() + style.px(2)
        # 細いボックスは、題名が入る高さまで上に広げる（すぐ下に置いたノードと重ねない）
        height, bottom = max(h * scale, bar), place(x, y)
        area = QtCore.QRectF(bottom.x(), bottom.y() - height, max(w * scale, bar), height)
        color = QtGui.QColor.fromRgbF(*[min(max(c, 0.0), 1.0) for c in box["color"]])
        painter.setPen(QtCore.Qt.NoPen)
        body = QtGui.QColor(color)
        body.setAlpha(70)
        painter.setBrush(body)
        painter.drawRoundedRect(area, 3, 3)
        head = QtCore.QRectF(area.x(), area.y(), area.width(), bar)
        painter.setBrush(color)
        painter.drawRoundedRect(head, 3, 3)
        painter.setPen(QtGui.QColor("#1A1A1A" if color.lightnessF() > 0.45 else "#F0F0F0"))
        text = head.adjusted(style.px(5), 0, -style.px(3), 0)
        painter.drawText(text, int(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft),
                         painter.fontMetrics().elidedText(
                             box["label"], QtCore.Qt.ElideRight, int(text.width())))

    def _paint_node(self, painter, node, place, scale):
        corner = place(node["pos"][0], node["pos"][1] + 0.3)
        width, height = max(scale, style.px(12)), max(scale * 0.3, style.px(7))
        middle = corner.y() + scale * 0.15
        painter.setPen(QtGui.QColor("#1A1A1A"))
        painter.setBrush(QtGui.QColor("#C8C8C8"))
        painter.drawRoundedRect(
            QtCore.QRectF(corner.x(), middle - height / 2.0, width, height), 2, 2)
        painter.setPen(QtGui.QColor("#DADADA"))
        painter.drawText(QtCore.QPointF(corner.x() + width + style.px(5),
                                        middle + painter.fontMetrics().ascent() / 2.0 - 1),
                         node["name"])


class SceneRoutine(style.Window):
    def __init__(self, parent=None):
        super(SceneRoutine, self).__init__(TITLE, 640, 460, parent)
        self.presets = [clean_preset(BASIC)]
        self.plan = None
        self.problem = ""       # プリセットのファイルを読めない理由

        # プリセット
        left = QtWidgets.QVBoxLayout()
        left.setSpacing(style.px(6))
        left.addWidget(style.label("プリセット", "caption"))
        self.listing = QtWidgets.QListWidget()
        self.listing.setFixedWidth(style.px(190))
        self.listing.currentRowChanged.connect(lambda *_: self.refresh())
        left.addWidget(self.listing, 1)
        self.save_button = style.button("＋ 今の状態を保存…", self.save_current)
        self.save_button.setToolTip(
            "/obj で選んだボックスとノード（選んでいなければ全部）と、フレーム範囲を保存")
        left.addWidget(self.save_button)
        self.rename_button = style.button("名前を変更…", self.rename)
        self.delete_button = style.button("削除…", self.delete)
        left.addLayout(style.row(self.rename_button, self.delete_button))

        # プレビュー
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(style.px(6))
        right.addWidget(style.label("プレビュー", "caption"))
        self.preview = Preview()
        right.addWidget(self.preview, 1)

        columns = QtWidgets.QHBoxLayout()
        columns.setSpacing(style.px(12))
        columns.addLayout(left)
        columns.addLayout(right, 1)
        self.body.addLayout(columns, 1)

        # 作るもの
        self.body.addWidget(style.label("作るもの", "caption"))
        self.use_boxes, self.use_nodes, self.use_frames = checks = [
            QtWidgets.QCheckBox() for _ in range(3)]
        for check in checks:
            check.setChecked(True)
            check.toggled.connect(lambda *_: self.refresh())
        options = style.row(*checks)
        options.setSpacing(style.px(18))
        self.body.addLayout(options)

        self.warning = style.label("", "warning")
        self.warning.setWordWrap(True)
        self.body.addWidget(self.warning)
        self.status = style.label()
        self.status.setWordWrap(True)
        self.create_button = style.button("作成", self.run, "primary")
        self.create_button.setDefault(True)     # Enterで実行
        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.create_button)
        self.body.addLayout(foot)

        self.reload()
        self.listing.setFocus()

    def enterEvent(self, event):
        """シーンを変えて戻ってきたら、調べ直す。"""
        self.refresh()
        super(SceneRoutine, self).enterEvent(event)

    # -- プリセット ----------------------------------------------------
    def current(self):
        return self.presets[max(self.listing.currentRow(), 0)]

    def reload(self, select=None):
        """ファイルを読み直して一覧に並べる。selectがなければ、最後に使ったものを選ぶ。"""
        try:
            mine, last = load()
            self.problem = ""
        except (OSError, ValueError) as e:
            mine, last = [], None
            self.problem = "プリセットを読めません（上書きを防ぐため、保存はできません）: {}\n{}".format(
                presets_path(), e)
        self.presets = [clean_preset(BASIC)] + mine
        names = [p["name"] for p in self.presets]
        select = select or last
        self.listing.blockSignals(True)
        self.listing.clear()
        self.listing.addItems(names)
        self.listing.setCurrentRow(names.index(select) if select in names else 0)
        self.listing.blockSignals(False)
        self.refresh()

    def _change(self, function, select=None):
        """ファイルを読み直してから変えて保存する。ほかのHoudiniで足したものを消さないため。"""
        try:
            mine, last = load()
            mine = function(mine)
            save(mine, select or last)
        except (OSError, ValueError) as e:
            common.message("プリセットを保存できませんでした。\n\n{}".format(e), TITLE, error=True)
            return False
        self.reload(select)
        return True

    def _ask_name(self, text, button, initial):
        """名前を聞く。やめたら None。"""
        choice, name = hou.ui.readInput(text, buttons=(button, "キャンセル"), title=TITLE,
                                        initial_contents=initial, default_choice=0, close_choice=1)
        name = name.strip()
        if choice != 0:
            return None
        if not name or name == BASIC["name"]:
            common.message("その名前は使えません。別の名前にしてください。", TITLE)
            return None
        return name

    def _confirm(self, text, button):
        return hou.ui.displayMessage(text, buttons=(button, "キャンセル"), title=TITLE,
                                     default_choice=1, close_choice=1) == 0

    def save_current(self):
        boxes, nodes = targets()
        picked = any(item.isSelected() for item in boxes + nodes)
        name = self._ask_name(
            "{}のボックス{}個、ノード{}個と、\n今のフレーム範囲を保存します。\n"
            "ノードのパラメータと接続は保存しません。\n\nプリセットの名前:".format(
                "選択中" if picked else "/obj の全部", len(boxes), len(nodes)),
            "保存", "" if self.listing.currentRow() <= 0 else self.current()["name"])
        if name is None:
            return
        if name in [p["name"] for p in self.presets] and not self._confirm(
                "「{}」はすでにあります。上書きしますか？".format(name), "上書き"):
            return
        preset = capture(name, boxes, nodes)

        def put(mine):
            names = [p["name"] for p in mine]
            if name in names:
                mine[names.index(name)] = preset
                return mine
            return mine + [preset]

        if self._change(put, name):
            self.status.setText("「{}」を保存しました".format(name))

    def rename(self):
        old = self.current()["name"]
        name = self._ask_name("新しい名前:", "変更", old)
        if name is None or name == old:
            return
        if name in [p["name"] for p in self.presets]:
            common.message("「{}」はすでにあります。".format(name), TITLE)
            return
        self._change(lambda mine: [dict(p, name=name) if p["name"] == old else p
                                   for p in mine], name)

    def delete(self):
        name = self.current()["name"]
        if self._confirm("プリセット「{}」を削除しますか？\n元に戻せません。".format(name), "削除"):
            self._change(lambda mine: [p for p in mine if p["name"] != name], BASIC["name"])

    # -- 表示 ----------------------------------------------------------
    def refresh(self, result=None):
        preset = self.current()
        frames, boxes, nodes = [c.isChecked() for c in (
            self.use_frames, self.use_boxes, self.use_nodes)]
        self.plan = plan = make_plan(preset, frames, boxes, nodes)
        self.preview.set_content(preset, plan, boxes, nodes)

        self.use_boxes.setText("ボックス {}個".format(len(preset["boxes"])))
        self.use_nodes.setText("ノード {}個".format(len(preset["nodes"])))
        self.use_frames.setText("フレーム範囲 {}（再生 {}）".format(
            _range_text(preset["frames"]["range"]), _range_text(preset["frames"]["playback"])))
        now = current_frames()
        self.use_frames.setToolTip("今の範囲: {}（再生 {}）\nフレーム範囲は、Ctrl+Zでは戻りません".format(
            _range_text(now["range"]), _range_text(now["playback"])))

        own = self.listing.currentRow() > 0 and not self.problem
        self.rename_button.setEnabled(own)
        self.delete_button.setEnabled(own)
        self.save_button.setEnabled(not self.problem)

        warnings = [self.problem] if self.problem else []
        if plan.missing:
            warnings.append("このHoudiniにないので作れないノード: " + _names(sorted(set(plan.missing))))
        self.warning.setText("\n".join(warnings))
        self.warning.setVisible(bool(warnings))

        todo = self.describe(plan)
        if result:
            text = result
        elif todo:
            text = todo + "します"
        elif not (frames or boxes or nodes):
            text = "作るものを選んでください"
        else:
            text = "作るものはありません"
        if plan.existing and not result:
            text += "\nすでにあるので作らないもの: " + _names(plan.existing)
        self.status.setText(text)
        self.create_button.setEnabled(bool(todo))

    @staticmethod
    def describe(plan):
        made = ["{}{}個".format(name, len(items)) for name, items in (
            ("ボックス", plan.boxes), ("ノード", plan.nodes)) if items]
        parts = ["と".join(made) + "を作成"] if made else []
        if plan.frames:
            parts.append("フレーム範囲を変更")
        return "、".join(parts)

    # -- 実行 ----------------------------------------------------------
    def run(self):
        self.refresh()      # 表示したあとで、シーンが変わったかもしれない
        plan, preset = self.plan, self.current()
        if not self.describe(plan):
            return
        try:
            boxes, nodes, failed = create(preset, plan)
        except hou.Error as e:
            self.refresh()
            common.message("途中で止まりました。Ctrl+Zで戻せます。\n\n{}".format(
                e.instanceMessage() or e), TITLE, error=True)
            return
        frame_items(boxes + nodes)
        if not self.problem:
            try:
                save(load()[0], preset["name"])     # 次に開いたとき、同じものを選ぶ
            except (OSError, ValueError):
                pass        # 覚えられなくても、作成には影響しない
        done = plan._replace(nodes=nodes)
        text = self.describe(done)
        text = text + "しました" if text else ""
        if failed:
            text = (text + "\n" if text else "") + "作れなかったノード: " + _names(failed)
        self.refresh(text)


def show():
    return common.show_window(SceneRoutine)
