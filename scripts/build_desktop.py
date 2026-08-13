from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    for name in ("build", "dist"):
        shutil.rmtree(ROOT / name, ignore_errors=True)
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
