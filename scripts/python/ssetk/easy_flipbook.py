# -*- coding: utf-8 -*-
"""
Easy Flipbook

今のビューポートをFlipbookで書き出し、FFmpegでmp4にまとめる。
出力先: $HIP/../flip/$HIPNAME_日時.mp4
"""
import datetime
import os
import shutil
import subprocess
import tempfile

import hou

TITLE = "Easy Flipbook"


def output_path():
    folder = os.path.normpath(os.path.join(hou.text.expandString("$HIP"), os.pardir, "flip"))
    stamp = datetime.datetime.now().strftime("%Y.%m.%d_%H.%M.%S")
    return os.path.join(folder, "{}_{}.mp4".format(hou.text.expandString("$HIPNAME"), stamp))


def ask_range():
    """(開始, 終了) を返す。キャンセルなら None。"""
    start, end = hou.playbar.playbackRange()
    button, values = hou.ui.readMultiInput(
        "出力するフレーム範囲を指定してください。\n出力先: $HIP/../flip/",
        ("開始フレーム", "終了フレーム"),
        initial_contents=(str(int(start)), str(int(end))),
        buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title=TITLE)
    if button:
        return None
    try:
        start, end = (int(v) for v in values)
    except ValueError:
        raise ValueError("フレームは整数で入力してください。")
    if end < start:
        raise ValueError("終了フレームが開始フレームより前です。")
    return start, end


def capture(viewer, folder, start, end):
    """ビューポートをjpgの連番で書き出す。"""
    settings = viewer.flipbookSettings().stash()
    settings.frameRange((start, end))
    settings.frameIncrement(1)
    settings.output(os.path.join(folder, "frame.$F4.jpg").replace("\\", "/"))
    settings.outputToMPlay(False)
    viewer.flipbook(viewer.curViewport(), settings)


def encode(ffmpeg, folder, start, video):
    """連番をmp4にまとめる。失敗したら RuntimeError。"""
    command = [
        ffmpeg, "-y", "-loglevel", "error",
        "-framerate", str(hou.fps()), "-start_number", str(start),
        "-i", os.path.join(folder, "frame.%04d.jpg"),
        # H.264は縦横とも偶数でないと書き出せないので、端を1ピクセル切る
        "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", video,
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=flags)
    if result.returncode:
        raise RuntimeError("FFmpegでエラーが起きました。\n" +
                           result.stdout.decode("utf-8", "replace"))


def make_video(viewer, ffmpeg, start, end, video):
    if not os.path.isdir(os.path.dirname(video)):
        os.makedirs(os.path.dirname(video))
    folder = tempfile.mkdtemp(prefix="ssetk_flipbook_")
    try:
        capture(viewer, folder, start, end)
        encode(ffmpeg, folder, start, video)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def run():
    try:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise RuntimeError("FFmpegが見つかりません。\n"
                               "FFmpegをインストールし、PATHに追加してください。")
        viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
        if viewer is None:
            raise RuntimeError("Scene Viewを開いてから実行してください。")
        frames = ask_range()
        if frames is None:
            return
        video = output_path()
        make_video(viewer, ffmpeg, frames[0], frames[1], video)
    except (ValueError, RuntimeError, OSError, hou.Error) as e:
        hou.ui.displayMessage(str(e), severity=hou.severityType.Error, title=TITLE)
        return
    hou.ui.showInFileBrowser(video)
