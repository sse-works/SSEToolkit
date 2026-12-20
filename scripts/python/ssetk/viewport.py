# -*- coding: utf-8 -*-
"""ビューポートとネットワークエディタの表示のツール。"""
import datetime
import os
from functools import partial

import hou
import nodegraphutils
from hutil.Qt import QtWidgets

from ssetk import common, notes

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
class DisplayOptions(QtWidgets.QDialog):
    """値を変えて「適用」を押すと、その項目だけをビューポートに反映する。"""

    def __init__(self, parent=None):
        super(DisplayOptions, self).__init__(parent)
        self.setWindowTitle("Quick Display Options")
        settings = self.settings()

        self.particle = QtWidgets.QComboBox()
        self.particle.addItems(["points", "lines", "discs", "pixels"])
        self.particle_size = QtWidgets.QDoubleSpinBox()
        self.particle_size.setRange(0.1, 100.0)
        self.particle_size.setValue(settings.particlePointSize() if settings else 2.0)
        self.normal = self._scale(settings.normalScale() if settings else 0.2)
        self.vector = self._scale(settings.vectorScale() if settings else 1.0)
        self.texture_2d = self._resolution(settings.textureMaxRes2D()[0] if settings else 2048)
        self.texture_3d = self._resolution(settings.textureMaxRes3D()[0] if settings else 256)

        grid = QtWidgets.QGridLayout(self)
        rows = (("パーティクルの表示", self.particle,
                 lambda s: hou.hscript("viewdisplay -P {} *".format(self.particle.currentText()))),
                ("パーティクルのサイズ", self.particle_size,
                 lambda s: hou.hscript("viewdisplay -p {} *".format(self.particle_size.value()))),
                ("法線の長さ", self.normal, lambda s: s.setNormalScale(self.normal.value())),
                ("ベクトルの長さ", self.vector, lambda s: s.setVectorScale(self.vector.value())),
                ("2Dテクスチャの最大解像度", self.texture_2d,
                 lambda s: s.setTextureMaxRes2D((self.texture_2d.value(),) * 2)),
                ("3Dテクスチャの最大解像度", self.texture_3d,
                 lambda s: s.setTextureMaxRes3D((self.texture_3d.value(),) * 3)))
        for row, (label, widget, function) in enumerate(rows):
            button = QtWidgets.QPushButton("適用")
            button.clicked.connect(partial(self.apply, function))
            grid.addWidget(QtWidgets.QLabel(label), row, 0)
            grid.addWidget(widget, row, 1)
            grid.addWidget(button, row, 2)

    @staticmethod
    def _scale(value):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(3)
        spin.setRange(0.001, 1000.0)
        spin.setSingleStep(0.1)
        spin.setValue(value)
        return spin

    @staticmethod
    def _resolution(value):
        spin = QtWidgets.QSpinBox()
        spin.setRange(64, 16384)
        spin.setValue(value)
        return spin

    @staticmethod
    def settings():
        viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
        return viewer.curViewport().settings() if viewer else None

    def apply(self, function, *_):
        if common.scene_viewer() is not None:
            function(self.settings())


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
