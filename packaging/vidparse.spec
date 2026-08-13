from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_data_files


ROOT = Path(SPECPATH).parent
datas = [
    (str(ROOT / "app" / "templates"), "app/templates"),
    (str(ROOT / "app" / "static"), "app/static"),
    (str(ROOT / "assets" / "vidparse.png"), "assets"),
]

try:
    import imageio_ffmpeg

    ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
    if ffmpeg.is_file():
        datas.append((str(ffmpeg), "ffmpeg"))
except (ImportError, OSError, RuntimeError):
    pass

datas.extend(collect_data_files("webview"))

analysis = Analysis(
    [str(ROOT / "app" / "desktop.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=["app.desktop", "app.main"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="VIDPARSE",
    console=False,
    icon=str(ROOT / "assets" / "vidparse.ico") if sys.platform == "win32" else None,
)
coll = COLLECT(
    exe,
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
