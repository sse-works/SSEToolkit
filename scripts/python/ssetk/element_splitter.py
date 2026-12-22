# -*- coding: utf-8 -*-
"""
Element Splitter

選択したSOPを、グループごと、またはアトリビュートの値ごとにBlastで分ける。
"""
import collections
import re

import hou
from hutil.Qt import QtCore, QtWidgets

from ssetk import common, style

TITLE = "Element Splitter"
MAX_WITHOUT_ASKING = 50
MAX_ROWS = 2000
UNCHECKED_NAME = "unchecked"

# text: 一覧に出す文字、count: 要素数、pattern: BlastのGroup、name: ノード名
Item = collections.namedtuple("Item", "text count pattern name")


def attribute_names(geo, use_points):
    """分けるのに使えるアトリビュート（ベクトルと配列を除く）の名前。"""
    attribs = geo.pointAttribs() if use_points else geo.primAttribs()
    usable = (hou.attribData.String, hou.attribData.Int, hou.attribData.Float)
    return sorted((a.name() for a in attribs
                   if a.size() == 1 and not a.isArrayType() and a.dataType() in usable),
                  key=lambda name: name.lower())


def node_name(text):
    """ノード名に使えない文字を「_」に置き換える。"""
    name = re.sub(r"[^A-Za-z0-9_.\-]", "_", text)
    return name if re.match(r"[A-Za-z_]", name) else "_" + name


def group_items(geo, use_points):
    if use_points:
        groups = [(g.name(), g.pointCount()) for g in geo.pointGroups()]
    else:
        groups = [(g.name(), g.primCount()) for g in geo.primGroups()]
    return [Item(name, count, name, node_name(name)) for name, count in groups]


def attribute_items(geo, use_points, attribute):
    find = geo.findPointAttrib if use_points else geo.findPrimAttrib
    kind = find(attribute).dataType()
    owner = "point" if use_points else "prim"
    type_name = {hou.attribData.String: "String", hou.attribData.Int: "Int"}.get(kind, "Float")
    values = getattr(geo, "{}{}AttribValues".format(owner, type_name))(attribute)
    items = []
    for value, count in sorted(collections.Counter(values).items()):
        if type_name == "String":
            # * や $ などを、ただの文字として扱わせる
            escaped = re.sub(r'([*?\[\]"\\$`])', r"\\\1", value)
            pattern = '@{}="{}"'.format(attribute, escaped)
            items.append(Item(value or "（空）", count, pattern,
                              node_name(value or attribute + "_empty")))
        else:
            text = "{:.6g}".format(value) if type_name == "Float" else str(value)
            items.append(Item(text, count, "@{}={}".format(attribute, value),
                              node_name("{}_{}".format(attribute, text))))
    return items


def free_name(parent, name):
    """使われている名前なら、_v2、_v3… を付ける。"""
    result, number = name, 2
    while parent.node(result) is not None:
        result = "{}_v{}".format(name, number)
        number += 1
    return result


def split(node, checked, unchecked, use_points, merge=True):
    """checkedを1つずつ、uncheckedをまとめて1つのBlastにする。作ったBlastの一覧を返す。"""
    parent = node.parent()
    outputs = [(item.name, item.pattern) for item in checked]
    if unchecked:
        outputs.append((UNCHECKED_NAME, " ".join(item.pattern for item in unchecked)))
    blasts = []
    for name, pattern in outputs:
        blast = parent.createNode("blast", free_name(parent, name))
        blast.setInput(0, node)
        blast.parm("group").set(pattern)
        blast.parm("grouptype").set("points" if use_points else "prims")
        blast.parm("negate").set(True)
        blast.moveToGoodPosition()
        blasts.append(blast)
    if merge:
        merged = parent.createNode("merge")
        for i, blast in enumerate(blasts):
            merged.setInput(i, blast)
        merged.moveToGoodPosition()
        merged.setDisplayFlag(True)
        merged.setRenderFlag(True)
    return blasts


class ElementSplitter(style.Window):
    def __init__(self, parent=None):
        super(ElementSplitter, self).__init__(TITLE, 340, 480, parent)
        self.node = None
        self.items = []
        self.problem = ""
        self._following = False

        self.body.addWidget(style.label("Blastで自動展開", "strong"))

        self.filter_group, filters = style.segments(
            ["Group", "Attribute"], 0, lambda _: self.reload())
        self.class_group, classes = style.segments(
            ["Point", "Primitive"], 0, lambda _: self.reload())
        self.attribute = QtWidgets.QComboBox()
        self.attribute.activated.connect(lambda *_: self.reload())
        form = QtWidgets.QGridLayout()
        form.setHorizontalSpacing(style.px(8))
        form.setVerticalSpacing(style.px(6))
        form.setColumnStretch(1, 1)
        for i, (text, field) in enumerate((("Filter", filters), ("Class", classes))):
            form.addWidget(style.label(text), i, 0)
            form.addLayout(field, i, 1)
        form.addWidget(style.label("Attribute"), 2, 0)
        form.addWidget(self.attribute, 2, 1)
        self.body.addLayout(form)

        self.source = style.ElidedLabel("", "hint")
        self.all_button = style.button("全選択", lambda: self.check_all(True), "language")
        self.none_button = style.button("全解除", lambda: self.check_all(False), "language")
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(style.px(6))
        head.addWidget(style.label("Preview", "caption"))
        head.addWidget(self.source, 1)
        head.addWidget(self.all_button)
        head.addWidget(self.none_button)
        self.body.addLayout(head)

        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.horizontalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QtWidgets.QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(style.px(22))
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(QtCore.Qt.NoFocus)
        self.table.setMinimumHeight(style.px(110))
        self.table.itemChanged.connect(lambda *_: self.update_status())
        self.body.addWidget(self.table, 1)

        self.body.addWidget(style.label("Options", "caption"))
        self.merge = QtWidgets.QCheckBox("Mergeでまとめる")
        self.merge.setChecked(True)
        self.rest = QtWidgets.QCheckBox("未チェック項目は一つのBlastにまとめる")
        for box in (self.merge, self.rest):
            box.toggled.connect(lambda *_: self.update_status())
            self.body.addWidget(box)

        self.status = style.label("")
        self.status.setWordWrap(True)
        self.split_button = style.button("Split", self.run, "primary")
        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.split_button)
        self.body.addLayout(foot)

        self.follow(hou.selectedNodes())

    # ---- 選択ノードを追いかける

    def showEvent(self, event):
        super(ElementSplitter, self).showEvent(event)
        if not self._following:
            hou.ui.addSelectionCallback(self.follow)
            self._following = True

    def hideEvent(self, event):
        super(ElementSplitter, self).hideEvent(event)
        if self._following:
            hou.ui.removeSelectionCallback(self.follow)
            self._following = False

    def follow(self, selection):
        """SOPが選ばれたら対象にする。選択が外れただけなら、今の対象を残す。"""
        nodes = [n for n in selection if isinstance(n, hou.SopNode)]
        try:
            if nodes and nodes[0] == self.node:
                return
            if self.node is not None:
                self.node.name()
        except hou.ObjectWasDeleted:    # 対象のノードが削除された
            self.node = None
        if nodes or self.node is None:
            self.node = nodes[0] if nodes else None
            self.reload()

    # ---- 一覧

    def use_points(self):
        return self.class_group.checkedId() == 0

    def by_attribute(self):
        return self.filter_group.checkedId() == 1

    def read_items(self):
        """今の設定で分けられるものを調べる。できないときは理由を付けて ValueError。"""
        if self.node is None:
            raise ValueError("SOPノードを選択してください")
        try:
            geo = self.node.geometry()
        except hou.ObjectWasDeleted:
            self.node = None
            raise ValueError("SOPノードを選択してください")
        except hou.Error:
            geo = None
        if geo is None:
            raise ValueError("ジオメトリを読めません。ノードのエラーを確認してください")
        kind = "Point" if self.use_points() else "Primitive"
        self.update_attributes(geo)
        if not self.by_attribute():
            items = group_items(geo, self.use_points())
            if not items:
                raise ValueError("{}のグループがありません".format(kind))
        else:
            if not self.attribute.count():
                raise ValueError("分けられる{}アトリビュートがありません".format(kind))
            items = attribute_items(geo, self.use_points(), self.attribute.currentText())
            if not items:
                raise ValueError("分ける対象がありません")
        if len(items) > MAX_ROWS:
            raise ValueError("{:,}種類あります。{:,}種類までにしてください".format(
                len(items), MAX_ROWS))
        return items

    def update_attributes(self, geo):
        names = attribute_names(geo, self.use_points())
        if names != [self.attribute.itemText(i) for i in range(self.attribute.count())]:
            current = self.attribute.currentText()
            self.attribute.clear()
            self.attribute.addItems(names)
            for name in (current, "name", "class"):
                if name in names:
                    self.attribute.setCurrentIndex(names.index(name))
                    break

    def reload(self):
        self.attribute.setEnabled(self.by_attribute())
        try:
            self.items, self.problem = self.read_items(), ""
        except ValueError as e:
            self.items, self.problem = [], str(e)
        self.source.set_full_text(self.node.name() if self.node is not None else "")
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.items))
        for row, item in enumerate(self.items):
            text = QtWidgets.QTableWidgetItem(item.text)
            text.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsUserCheckable)
            text.setCheckState(QtCore.Qt.Checked)
            text.setToolTip(item.text)
            count = QtWidgets.QTableWidgetItem("{:,}".format(item.count))
            count.setFlags(QtCore.Qt.ItemIsEnabled)
            count.setTextAlignment(int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter))
            self.table.setItem(row, 0, text)
            self.table.setItem(row, 1, count)
        self.table.blockSignals(False)
        self.update_status()

    def check_all(self, checked):
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(
                QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked)
        self.table.blockSignals(False)
        self.update_status()

    def divided(self):
        """(チェックした項目, 1つにまとめる項目)"""
        checked, unchecked = [], []
        for row, item in enumerate(self.items):
            on = self.table.item(row, 0).checkState() == QtCore.Qt.Checked
            (checked if on else unchecked).append(item)
        return checked, unchecked if self.rest.isChecked() else []

    def update_status(self):
        checked, unchecked = self.divided()
        problem = self.problem or ("" if checked else "項目を1つ以上チェックしてください")
        self.status.setText(
            problem or "Blast {}個".format(len(checked) + bool(unchecked)))
        self.split_button.setEnabled(not problem)
        self.all_button.setEnabled(bool(self.items))
        self.none_button.setEnabled(bool(self.items))

    # ---- 実行

    def run(self):
        before = self.items
        try:
            now = self.read_items()
        except ValueError:
            now = None
        if now != before:       # 一覧を出したあとで、ジオメトリが変わった
            self.reload()
            if not self.problem:
                self.status.setText("内容が変わったので、一覧を更新しました")
            return
        checked, unchecked = self.divided()
        total = len(checked) + bool(unchecked)
        if total > MAX_WITHOUT_ASKING and hou.ui.displayMessage(
                "Blastを{}個作ります。続けますか？".format(total),
                buttons=("OK", "Cancel"), close_choice=1, title=TITLE):
            return
        try:
            with hou.undos.group(TITLE):
                split(self.node, checked, unchecked, self.use_points(), self.merge.isChecked())
        except hou.Error as e:
            common.message(str(e), TITLE, error=True)


def show():
    return common.show_window(ElementSplitter)
