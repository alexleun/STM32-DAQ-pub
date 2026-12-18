"""Build the portable Windows release folder and ZIP.

Run from anywhere:

    python host\\packaging\\build.py

Output:
    dist\\STM32-DAQ-<version>-win64\\   portable folder
    dist\\STM32-DAQ-<version>-win64.zip
"""
from __future__ import annotations

import argparse
import ast
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
HOST = PACKAGING.parent
ROOT = HOST.parent


def read_version() -> str:
    source = (HOST / "stm32daq" / "__init__.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "__version__":
                value = node.value
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    return value.value
    raise SystemExit("cannot find __version__ in host/stm32daq/__init__.py")


VERSION = read_version()
RELEASE_NAME = f"STM32-DAQ-{VERSION}-win64"


def _version_tuple() -> tuple[int, int, int, int]:
    core = VERSION.split("-", 1)[0]
    parts = [int(piece) if piece.isdigit() else 0 for piece in core.split(".")]
    while len(parts) < 4:
        parts.append(0)
    return parts[0], parts[1], parts[2], parts[3]


def _version_info(description: str, internal_name: str, filename: str) -> str:
    major, minor, patch, build = _version_tuple()
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, {build}),
    prodvers=({major}, {minor}, {patch}, {build}),
    mask=0x3f,
    flags=0x0,
    OS=0x4,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', 'STM32-DAQ'),
        StringStruct('FileDescription', '{description}'),
        StringStruct('FileVersion', '{VERSION}'),
        StringStruct('InternalName', '{internal_name}'),
        StringStruct('OriginalFilename', '{filename}'),
        StringStruct('ProductName', 'STM32-DAQ'),
        StringStruct('ProductVersion', '{VERSION}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def write_version_info() -> None:
    (PACKAGING / "version_info.txt").write_text(
        _version_info("STM32-DAQ host application", "STM32-DAQ", "STM32-DAQ.exe"),
        encoding="utf-8",
    )
    (PACKAGING / "version_info_cli.txt").write_text(
        _version_info("STM32-DAQ command line tools", "daq", "daq.exe"),
        encoding="utf-8",
    )


def run(command: list[str], *, cwd: Path) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=cwd, check=True)


def build() -> Path:
    work = ROOT / "build" / "host" / "work"
    dist = ROOT / "build" / "host" / "dist"
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(dist, ignore_errors=True)
    write_version_info()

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
    readme = (PACKAGING / "README.txt").read_text(encoding="utf-8")
    (release / "README.txt").write_text(
        readme.replace("@VERSION@", VERSION), encoding="utf-8", newline="\r\n"
    )

    docs = release / "docs"
    (docs / "images").mkdir(parents=True, exist_ok=True)
    for name in (
        "HOST_APP.md",
        "GUI_PERFORMANCE.md",
        "NETWORK_TROUBLESHOOTING.md",
    ):
        source = ROOT / "docs" / name
        if source.exists():
            shutil.copy2(source, docs / name)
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
