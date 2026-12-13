"""One-click PyInstaller packager to build a standalone Windows green EXE for GitHub Releases."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    sep = ";" if sys.platform.startswith("win") else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--name",
        "UltraColabAPI",
        "--add-data",
        f"{ROOT / 'app' / 'static'}{sep}app/static",
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "websockets",
        str(ROOT / "app" / "main.py"),
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    print("\n✅ 打包完成！输出文件位于 dist/UltraColabAPI.exe，可直接压缩上传至 GitHub Releases。")


if __name__ == "__main__":
    main()
