"""Build the portable Windows release folder and ZIP.

Run from anywhere:

    python host\\packaging\\build.py

Output:
    dist\\STM32-DAQ-<version>-win64\\   portable folder
    dist\\STM32-DAQ-<version>-win64.zip
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
HOST = PACKAGING.parent
ROOT = HOST.parent
VERSION = "0.1.0"
RELEASE_NAME = f"STM32-DAQ-{VERSION}-win64"


def run(command: list[str], *, cwd: Path) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=cwd, check=True)


def build() -> Path:
    work = ROOT / "build" / "host" / "work"
    dist = ROOT / "build" / "host" / "dist"
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(dist, ignore_errors=True)

    icon = PACKAGING / "stm32daq.ico"
    if not icon.exists():
        run([sys.executable, str(PACKAGING / "make_icon.py")], cwd=HOST)

    for spec in ("stm32daq.spec", "daq.spec"):
        run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--clean",
                "--distpath",
                str(dist),
                "--workpath",
                str(work),
                str(PACKAGING / spec),
            ],
            cwd=HOST,
        )
    return dist


def assemble(dist: Path) -> Path:
    release = ROOT / "dist" / RELEASE_NAME
    shutil.rmtree(release, ignore_errors=True)
    release.mkdir(parents=True)

    gui = dist / "STM32-DAQ"
    if not (gui / "STM32-DAQ.exe").exists():
        raise SystemExit(f"missing GUI build at {gui}")
    for item in gui.iterdir():
        target = release / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)

    shutil.copy2(dist / "daq.exe", release / "daq.exe")
    shutil.copy2(PACKAGING / "README.txt", release / "README.txt")

    manual = ROOT / "docs" / "HOST_APP.md"
    if manual.exists():
        docs = release / "docs"
        (docs / "images").mkdir(parents=True, exist_ok=True)
        shutil.copy2(manual, docs / "HOST_APP.md")
        image = ROOT / "docs" / "images" / "host-app.png"
        if image.exists():
            shutil.copy2(image, docs / "images" / "host-app.png")

    archive = ROOT / "dist" / f"{RELEASE_NAME}.zip"
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for item in release.rglob("*"):
            if item.is_file():
                bundle.write(item, item.relative_to(release.parent))
    print(f"release: {release}")
    print(f"archive: {archive} ({archive.stat().st_size / 1024 / 1024:.1f} MB)")
    return release


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the portable host release")
    parser.add_argument("--assemble-only", action="store_true", help="reuse the last PyInstaller output")
    args = parser.parse_args(argv)

    dist = ROOT / "build" / "host" / "dist"
    if not args.assemble_only:
        dist = build()
    assemble(dist)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
