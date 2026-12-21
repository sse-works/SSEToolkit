# -*- coding: utf-8 -*-
"""ビューポートとネットワークエディタの表示のツール。"""
import datetime
import os
from functools import partial

import hou
import nodegraphutils
from hutil.Qt import QtCore, QtGui, QtWidgets

from ssetk import common, notes, style

SCREENSHOT_KEY = "ssetk_screenshot"
SCREENSHOT_WIDTH = 4.0


# ---- スクリーンショット --------------------------------------------------
def capture(viewer, path):
    """今のビューポートを1枚の画像に保存する。"""
    frame = hou.frame()
    settings = viewer.flipbookSettings().stash()
    settings.frameRange((frame, frame))
    settings.output(path.replace("\\", "/"))
    settings.outputToMPlay(False)
    viewer.flipbook(viewer.curViewport(), settings)
    if not os.path.isfile(path):
        raise RuntimeError("画像を保存できませんでした。\n" + path)


def save_screenshot():
    title = "Viewportshot"
    viewer = common.scene_viewer()
    if viewer is None:
        return
    name = "{}_{:%Y%m%d}.jpg".format(hou.text.expandString("$HIPNAME"), datetime.datetime.now())
    path = hou.ui.selectFile(title="画像の保存先", default_value=name,
                             file_type=hou.fileType.Image, chooser_mode=hou.fileChooserMode.Write)
    if not path:
        return
    try:
        capture(viewer, hou.text.expandString(path))
    except (hou.Error, RuntimeError) as e:
        common.message(str(e), title, True)


def _set_images(network, images):
    nodegraphutils.saveBackgroundImages(network, images)
    for pane in hou.ui.paneTabs():
        if pane.type() == hou.paneTabType.NetworkEditor and pane.pwd() == network:
            pane.setBackgroundImages(images)


def _screenshot_deleted(path, node, **_):     # このときは、もうuserDataを読めない
    network = node.parent()
    _set_images(network, [i for i in nodegraphutils.loadBackgroundImages(network)
                          if i.path() != path])


def _screenshot_flag(node, **_):
    brightness = 1.0
    if node.isGenericFlagSet(hou.nodeFlag.Bypass):
        brightness = 0.0
    elif node.isGenericFlagSet(hou.nodeFlag.Template):
        brightness = 0.5
    images = nodegraphutils.loadBackgroundImages(node.parent())
    for image in images:
        if image.path() == node.userData(SCREENSHOT_KEY):
            image.setBrightness(brightness)
    _set_images(node.parent(), images)


def screenshot_to_network():
    """ビューポートの画像を、ネットワークエディタに貼る。画像は $HIP/screenshots に保存する。"""
    title = "Screenshot to NetworkView"
    if hou.hipFile.isNewFile():
        common.message("画像をシーンと同じ場所に保存するので、先にシーンを保存してください。", title)
        return None
    viewer, editor = common.scene_viewer(), common.network_editor()
    if viewer is None or editor is None:
        return None
    now = datetime.datetime.now()
    name = "{}.{:%Y%m%d_%H%M%S}.jpg".format(hou.text.expandString("$HIPNAME"), now)
    folder = os.path.join(hou.text.expandString("$HIP"), "screenshots")
    path = os.path.join(folder, name)
    nodes = hou.selectedNodes()
    try:
        os.makedirs(folder, exist_ok=True)
        capture(viewer, path)
        width, height = hou.imageResolution(path.replace("\\", "/"))
    except (hou.Error, OSError, RuntimeError) as e:
        common.message(str(e), title, True)
        return None

    network = nodes[-1].parent() if nodes else editor.pwd()
    with hou.undos.group(title):
        null = network.createNode("null", "screenshot")
        if nodes:
            size = nodes[-1].size()
            null.setPosition(nodes[-1].position() + hou.Vector2(size.x() * 2, -size.y() * 2))
        else:
            null.setPosition(editor.visibleBounds().center())
        null.setUserData("nodeshape", "camera")
        null.setColor(hou.Color(0.3, 0.3, 0.3))
        null.setComment("{:%Y.%m.%d %H:%M:%S}  {:g}F".format(now, hou.frame()))
        null.setGenericFlag(hou.nodeFlag.DisplayComment, True)

        image = hou.NetworkImage()
        image.setPath("$HIP/screenshots/" + name)
        image.setRelativeToPath(null.path())
        bottom = -0.8 - SCREENSHOT_WIDTH * height / width
        image.setRect(hou.BoundingRect(0, bottom, SCREENSHOT_WIDTH, -0.8))
        null.setUserData(SCREENSHOT_KEY, image.path())
        _set_images(network, list(nodegraphutils.loadBackgroundImages(network)) + [image])
    # Nullを消すと画像も消える。BypassやTemplateで暗くなる（シーンを開き直すまで）
    null.addEventCallback((hou.nodeEventType.BeingDeleted,),
                          partial(_screenshot_deleted, image.path()))
    null.addEventCallback((hou.nodeEventType.FlagChanged,), _screenshot_flag)
    return null


# ---- カメラ --------------------------------------------------------------
def cameras():
    found = []
    for node in hou.node("/obj").allSubChildren():
        if node.type().category() == hou.objNodeTypeCategory():
            name = node.type().nameComponents()[2].lower()
            if name == "cam" or name.startswith("sse_scenescaledcamera"):
                found.append(node)
    return found


def _camera_names(nodes):
    """名前が重なるときだけ、パスで表す。"""
    names = [n.name() for n in nodes]
    return [n.path() if names.count(n.name()) > 1 else n.name() for n in nodes]


def _cameras_or_message():
    nodes = cameras()
    if not nodes:
        common.message("シーンにカメラがありません。", "Select Camera")
    return nodes


class CameraButtons(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super(CameraButtons, self).__init__(parent)
        self.setWindowTitle("Select Camera")
        inside = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(inside)
        nodes = cameras()
        for node, name in zip(nodes, _camera_names(nodes)):
            button = QtWidgets.QPushButton(name)
            button.clicked.connect(partial(self.choose, node.path()))
            column.addWidget(button)
        column.addStretch()
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(inside)
        QtWidgets.QVBoxLayout(self).addWidget(area)

    def choose(self, path, *_):
        viewer, camera = common.scene_viewer(), hou.node(path)
        if viewer is not None and camera is not None:
            viewer.curViewport().setCamera(camera)
        self.close()


def camera_buttons():
    if _cameras_or_message():
        common.show_window(CameraButtons)


def camera_list():
    nodes, viewer = _cameras_or_message(), common.scene_viewer()
    if nodes and viewer is not None:
        chosen = hou.ui.selectFromList(_camera_names(nodes), exclusive=True,
                                       message="カメラを選んでください", title="Select Camera")
        if chosen:
            viewer.curViewport().setCamera(nodes[chosen[0]])


# ---- 表示の設定 ----------------------------------------------------------
PARTICLE_TYPES = ("points", "lines", "discs", "pixels")
TEXTURE_PRESETS = (256, 512, 1024, 2048, 4096)


def _number_text(value):
    """0.2 → "0.2"、0.125 → "0.125"。小数は3桁まで。"""
    text = "{:.3f}".format(value).rstrip("0")
    return text + "0" if text.endswith(".") else text


class DisplayOptions(style.Window):
    """開いたときのビューポートの値を表示し、枠ごとの「Apply」でその項目だけを反映する。"""

    def __init__(self, parent=None):
        super(DisplayOptions, self).__init__("Quick Display Options", 300, 10, parent)
        settings = self.settings()
        self.apply_buttons = []

        # パーティクル
        box = self._box("Particle Settings")
        self.particle_group = QtWidgets.QButtonGroup(self)
        current = str(settings.particleDisplayType()).rsplit(".", 1)[-1].lower() if settings else "points"
        for i, name in enumerate(PARTICLE_TYPES):
            radio = QtWidgets.QRadioButton(name)
            radio.setChecked(name == current)
            self.particle_group.addButton(radio, i)
            box.addWidget(radio)
        box.addWidget(style.label("Particle Size"))
        self.particle_size = QtWidgets.QDoubleSpinBox()
        self.particle_size.setDecimals(1)
        self.particle_size.setRange(0.1, 100.0)
        self.particle_size.setValue(settings.particlePointSize() if settings else 2.0)
        box.addWidget(self.particle_size)
        self._apply(box, "Apply Particle Settings", self.apply_particle)

        # 法線とベクトル
        self.normal_slider, self.normal = self._scale_box(
            "Normal Scale", settings.normalScale() if settings else 0.2,
            "Apply Normal Scale", lambda s, v: s.setNormalScale(v))
        self.vector_slider, self.vector = self._scale_box(
            "Vector Scale", settings.vectorScale() if settings else 1.0,
            "Apply Vector Scale", lambda s, v: s.setVectorScale(v))

        # テクスチャ。数字のボタンは、下の欄に値を入れるだけ
        self.texture_3d_group, self.texture_3d = self._texture_box(
            "3D Texture Max Resolution", settings.textureMaxRes3D()[0] if settings else 256,
            "Apply 3D Texture Max Res", lambda s, v: s.setTextureMaxRes3D((v,) * 3))
        self.texture_2d_group, self.texture_2d = self._texture_box(
            "2D Texture Max Resolution", settings.textureMaxRes2D()[0] if settings else 2048,
            "Apply 2D Texture Max Res", lambda s, v: s.setTextureMaxRes2D((v,) * 2))
        self.body.addStretch(1)
        self.resize(self.width(), self.sizeHint().height())

    # -- 部品 ----------------------------------------------------------
    def _box(self, title):
        box = QtWidgets.QGroupBox(title)
        layout = QtWidgets.QVBoxLayout(box)
        layout.setSpacing(style.px(4))
        self.body.addWidget(box)
        return layout

    def _apply(self, box, text, function, field=None):
        button = style.button(text, function)
        self.apply_buttons.append(button)
        box.addWidget(button)
        if field is not None:       # 欄の値が範囲外のときは押せない
            field.textChanged.connect(lambda *_: button.setEnabled(field.hasAcceptableInput()))
            button.setEnabled(field.hasAcceptableInput())

    @staticmethod
    def _field(text, validator):
        validator.setLocale(QtCore.QLocale.c())     # 小数点はいつも "."
        field = QtWidgets.QLineEdit(text)
        field.setValidator(validator)
        return field

    def _scale_box(self, title, value, apply_text, setter):
        box = self._box(title)
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        slider.setRange(1, 100)         # 0.1 〜 10.0
        slider.setValue(int(value * 10))
        validator = QtGui.QDoubleValidator(0.1, 100.0, 3)
        validator.setNotation(QtGui.QDoubleValidator.StandardNotation)
        field = self._field(_number_text(value), validator)

        def from_slider(number):
            field.blockSignals(True)
            field.setText("{:.1f}".format(number / 10.0))
            field.blockSignals(False)
            field.textChanged.emit(field.text())

        def from_field(text):
            try:
                number = int(float(text) * 10)
            except ValueError:
                return
            slider.blockSignals(True)       # 入力中の値を、スライダーで丸めない
            slider.setValue(number)
            slider.blockSignals(False)

        slider.valueChanged.connect(from_slider)
        field.textChanged.connect(from_field)
        box.addWidget(slider)
        box.addWidget(field)
        self._apply(box, apply_text, lambda: self.apply(setter, float(field.text())), field)
        return slider, field

    def _texture_box(self, title, value, apply_text, setter):
        box = self._box(title)
        group, presets = style.segments([str(n) for n in TEXTURE_PRESETS], -1,
                                        lambda i: (field.setText(str(TEXTURE_PRESETS[i])),
                                                   light(field.text())))
        group.setExclusive(False)       # 欄の値がどれとも違えば、どれも光らせない
        field = self._field(str(value), QtGui.QIntValidator(64, 4096))

        def light(text):
            for i, number in enumerate(TEXTURE_PRESETS):
                group.button(i).setChecked(text == str(number))

        field.textChanged.connect(light)
        light(field.text())
        box.addLayout(presets)
        box.addWidget(field)
        self._apply(box, apply_text, lambda: self.apply(setter, int(field.text())), field)
        return group, field

    # -- 反映 ----------------------------------------------------------
    @staticmethod
    def settings():
        viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
        return viewer.curViewport().settings() if viewer else None

    def apply(self, setter, value):
        if common.scene_viewer() is not None:
            setter(self.settings(), value)

    def apply_particle(self):
        """表示タイプとサイズは、すべてのビューポートに反映する。"""
        if common.scene_viewer() is None:
            return
        checked = self.particle_group.checkedId()
        if checked >= 0:
            hou.hscript("viewdisplay -P {} *".format(PARTICLE_TYPES[checked]))
        hou.hscript("viewdisplay -p {} *".format(self.particle_size.value()))


def display_options():
    return common.show_window(DisplayOptions)


def toggle_background():
    """背景の明るいテーマと暗いテーマを切り替える。"""
    viewer = common.scene_viewer()
    if viewer is None:
        return
    scheme = hou.viewportColorScheme
    light = viewer.curViewport().settings().colorScheme() == scheme.Light
    for viewport in viewer.viewports():
        viewport.settings().setColorScheme(scheme.Dark if light else scheme.Light)


def reset_viewport():
    try:
        from labsopui import reset_viewport as labs
    except ImportError:
        common.message("SideFX Labsが必要です。", "Labs Reset Viewport", True)
        return
    labs.resetSceneViewers()


def toggle_update():
    """更新モードのAuto UpdateとManualを切り替える。"""
    mode = hou.updateMode
    auto = hou.updateModeSetting() == mode.AutoUpdate
    hou.setUpdateMode(mode.Manual if auto else mode.AutoUpdate)


def open_render_view():
    title = "Open Render View"
    nodes = [n for n in hou.selectedNodes() if isinstance(n, hou.RopNode)]
    if nodes:
        tab = hou.ui.curDesktop().createFloatingPaneTab(hou.paneTabType.IPRViewer)
        tab.setRopNode(nodes[0])
    else:
        tab = hou.ui.paneTabOfType(hou.paneTabType.IPRViewer)
        if tab is None or tab.ropNode() is None:
            common.message("レンダリングするROPノードを選択してください。", title)
            return
        tab.killRender()
    tab.startRender()


# ---- ウィンドウ ----------------------------------------------------------
def _floating(pane_type):
    return hou.ui.curDesktop().createFloatingPaneTab(pane_type)


def open_spreadsheet():
    return _floating(hou.paneTabType.DetailsView)


def open_obj_network():
    _floating(hou.paneTabType.NetworkEditor).cd("/obj")


def open_rop_network():
    _floating(hou.paneTabType.NetworkEditor).cd("/out")


def open_python_panel():
    return _floating(hou.paneTabType.PythonPanel)


def create_big_sticky():
    nodes = common.selected("Create Big Sticky")
    if not nodes:
        return None
    with hou.undos.group("Create Big Sticky"):
        note = notes.create(nodes, "Note", 3.0, (6.5, 5.0))
        note.setTextColor(hou.Color(0.84, 0.84, 0.84))
        note.setColor(hou.Color(0.32, 0.32, 0.32))
        note.setDrawBackground(False)
    return note
