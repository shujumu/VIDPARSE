from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def create_macos_icon() -> None:
    if sys.platform != "darwin":
        return
    iconset = ROOT / "build" / "vidparse.iconset"
    iconset.mkdir(parents=True, exist_ok=True)
    source = ROOT / "assets" / "vidparse.png"
    for size in (16, 32, 128, 256, 512):
        subprocess.run(
            ["sips", "-z", str(size), str(size), str(source), "--out", str(iconset / f"icon_{size}x{size}.png")],
            check=True,
        )
        subprocess.run(
            ["sips", "-z", str(size * 2), str(size * 2), str(source), "--out", str(iconset / f"icon_{size}x{size}@2x.png")],
            check=True,
        )
    subprocess.run(
        ["iconutil", "-c", "icns", str(iconset), "-o", str(ROOT / "assets" / "vidparse.icns")],
        check=True,
    )


def main() -> None:
    for name in ("build", "dist"):
        shutil.rmtree(ROOT / name, ignore_errors=True)
    create_macos_icon()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            str(ROOT / "packaging" / "vidparse.spec"),
        ],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    main()
