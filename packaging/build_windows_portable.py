"""Build the portable Windows (64-bit) download: unzip and double-click, no Python install needed.

Runs on any OS with Python 3.10+ and pip (it downloads Windows wheels; nothing is compiled):

    python packaging/build_windows_portable.py            # -> dist/OmanFeasibilityTool-Windows-x64.zip

Contents of the zip (top folder OmanFeasibilityTool/):
  python/                         the official python.org CPython for Windows (NuGet package "python")
  python/Lib/site-packages/       requirements.txt without test/OCR packages, pinned to
                                  packaging/requirements-lock.txt (the versions the test suite passed with)
  app/                            every file tracked by git (program, Oman seed database, samples, docs)
  Start Oman Feasibility Tool.bat runs app/launch.py with that Python only
  README-FIRST.txt
"""
from __future__ import annotations

import argparse
import compileall
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = Path(__file__).resolve().parent
PY_VERSION = "3.12.10"  # Python minor version must match the lock file's wheels (cp312)
NUGET_URL = "https://api.nuget.org/v3-flatcontainer/python/{v}/python.{v}.nupkg"
# Not shipped: test tools, and OCR (rapidocr/onnxruntime/OpenCV are large; PDF text layers still work)
EXCLUDE = {"pytest", "numpy-financial", "rapidocr_onnxruntime"}
NAME = "OmanFeasibilityTool"


def runtime_requirements() -> list[str]:
    out = []
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        req = line.split("#", 1)[0].strip()
        if req and req.split(">")[0].split("=")[0].split("<")[0].strip() not in EXCLUDE:
            out.append(req)
    return out


def fetch_python(dest: Path, version: str) -> None:
    data = urllib.request.urlopen(NUGET_URL.format(v=version), timeout=300).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            if info.filename.startswith("tools/") and not info.is_dir():
                target = dest / info.filename[len("tools/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info))
    if not (dest / "python.exe").exists():
        sys.exit("python.exe not found in the NuGet package")


def install_packages(site: Path, py_minor: str) -> None:
    reqs = site.parent / "_requirements.txt"
    reqs.write_text("\n".join(runtime_requirements()) + "\n")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                           "--target", str(site), "--platform", "win_amd64",
                           "--python-version", py_minor, "--implementation", "cp", "--only-binary=:all:",
                           "-r", str(reqs), "-c", str(PKG / "requirements-lock.txt")])
    reqs.unlink()
    shutil.rmtree(site / "bin", ignore_errors=True)  # console scripts written for the build machine


def copy_app(dest: Path) -> int:
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    n = 0
    for f in filter(None, files):
        if f.startswith("packaging/") or not (ROOT / f).is_file():
            continue
        target = dest / f
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, target)
        n += 1
    return n


def write_crlf(path: Path, text: str) -> None:
    path.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--python", default=PY_VERSION, help="CPython version from NuGet (3.12.x)")
    args = ap.parse_args()

    out = Path(args.out).resolve()
    stage = out / NAME
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    print("Downloading Python", args.python, "for Windows ...")
    fetch_python(stage / "python", args.python)
    site = stage / "python" / "Lib" / "site-packages"
    print("Installing packages (Windows wheels, pinned) ...")
    install_packages(site, ".".join(args.python.split(".")[:2]))
    print("Copying the app ...", copy_app(stage / "app"), "files")
    for must in ("Home.py", "launch.py", "ofa/data/seed/oman_parameters.json", ".streamlit/config.toml"):
        if not (stage / "app" / must).exists():
            sys.exit(f"missing from the app copy: {must}")
    print("Pre-compiling ...")
    compileall.compile_dir(str(site), quiet=1, workers=0)
    compileall.compile_dir(str(stage / "app"), quiet=1, workers=0)
    write_crlf(stage / "Start Oman Feasibility Tool.bat", (PKG / "windows" / "start.bat").read_text())
    write_crlf(stage / "README-FIRST.txt", (PKG / "windows" / "README-FIRST.txt").read_text())

    zpath = out / f"{NAME}-Windows-x64.zip"
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out).as_posix())
    print(f"Done: {zpath} ({zpath.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
