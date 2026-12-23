from pathlib import Path
import shutil
import sys

from PyInstaller.utils.hooks import collect_data_files


ROOT = Path(SPECPATH).parent
datas = [
    (str(ROOT / "app" / "templates"), "app/templates"),
    (str(ROOT / "app" / "static"), "app/static"),
    (str(ROOT / "assets" / "vidparse.png"), "assets"),
]

import imageio_ffmpeg

# yt-dlp locates its tools by the standard executable name.
ffmpeg = Path(workpath) / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
shutil.copy2(imageio_ffmpeg.get_ffmpeg_exe(), ffmpeg)
datas.append((str(ffmpeg), "ffmpeg"))

datas.extend(collect_data_files("webview"))
datas.extend(collect_data_files("faster_whisper", includes=["assets/*.onnx"]))

scripts = [str(ROOT / "app" / "desktop.py")]
if sys.platform == "win32":
    scripts.append(str(ROOT / "app" / "mcp_server.py"))

analysis = Analysis(
    scripts,
    pathex=[str(ROOT)],
    datas=datas,
    excludes=["imageio_ffmpeg"],
    hiddenimports=["app.desktop", "app.main"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    [item for item in analysis.scripts if item[0] != "mcp_server"],
    [],
    exclude_binaries=True,
    name="VIDPARSE",
    console=False,
    icon=str(ROOT / "assets" / "vidparse.ico") if sys.platform == "win32" else None,
)
helpers = []
if sys.platform == "win32":
    # stdio needs a console executable. Share the frozen dependencies with the GUI.
    helpers.append(EXE(
        pyz,
        [item for item in analysis.scripts if item[0] != "desktop"],
        [],
        exclude_binaries=True,
        name="VIDPARSE-MCP",
        console=True,
        icon=str(ROOT / "assets" / "vidparse.ico"),
    ))

coll = COLLECT(
    exe,
    *helpers,
    analysis.binaries,
    analysis.datas,
    name="VIDPARSE",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="VIDPARSE.app",
        icon=str(ROOT / "assets" / "vidparse.icns"),
        bundle_identifier="io.vidparse.app",
    )
