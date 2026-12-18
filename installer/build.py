"""Build a private Windows x64 runtime from verified binary distributions."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = ROOT / "build" / "win"
DIST = ROOT / "dist"
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text())
PROJECT = CONFIG["project"]
PUBLISHER = CONFIG["tool"]["prontuarios"]["publisher"]
AUTHOR = PROJECT["authors"][0]["name"]
LOCK = json.loads((HERE / "windows.lock.json").read_text())
VERSION = PROJECT["version"]
NAME = f"SAME-digital-{VERSION}-windows-x64"
FORBIDDEN = {
    ".pdf",
    ".bak",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".sql",
    ".fdb",
    ".fbk",
    ".pem",
    ".key",
    ".pfx",
    ".env",
    ".log",
}


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(path: Path, expected: str) -> None:
    if sha256(path) != expected:
        raise ValueError(f"SHA-256 divergente em {path.name}")


def dependencies() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, item in LOCK["native"].items():
        path = CACHE / name
        if not path.exists():
            partial = path.with_suffix(".part")
            urllib.request.urlretrieve(item["url"], partial)
            verify(partial, item["sha256"])
            partial.replace(path)
        verify(path, item["sha256"])
    locked = LOCK["wheels"]
    versions = {name.split("-")[0].lower(): name.split("-")[1] for name in locked}
    for pin in PROJECT["dependencies"] + PROJECT["optional-dependencies"]["desktop"]:
        package, version = pin.split("==")
        if versions.get(package.lower().replace("-", "_")) != version:
            raise ValueError(f"Atualize o manifesto de distribuição para {package}")
    wheels = CACHE / "wheels"
    if not all((wheels / name).exists() for name in locked):
        pins = CACHE / "wheels.txt"
        pins.write_text(
            "".join(
                f"{name.split('-')[0]}=={name.split('-')[1]} --hash=sha256:{digest}\n"
                for name, digest in locked.items()
            )
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--platform",
                "win_amd64",
                "--python-version",
                "314",
                "--implementation",
                "cp",
                "--abi",
                "cp314",
                "--only-binary=:all:",
                "--require-hashes",
                "--dest",
                str(wheels),
                "-r",
                str(pins),
            ],
            check=True,
        )
    for name, digest in locked.items():
        verify(wheels / name, digest)


def needed(name: str) -> bool:
    path = Path(name)
    if path.suffix in {".exe", ".pyi", ".h", ".lib"} or "tests" in path.parts:
        return False
    if name.startswith("PySide6/"):
        if len(path.parts) == 2:
            if path.name.startswith(("Qt6", "Qt")):
                return path.stem.removeprefix("Qt").removeprefix("6") in {
                    "Core",
                    "Gui",
                    "Widgets",
                    "Pdf",
                    "PdfWidgets",
                    "Svg",
                    "Network",
                    "PrintSupport",
                }
            return path.suffix in {".dll", ".py", ".json"}
        return name.startswith("PySide6/support/") or path.name in {
            "qwindows.dll",
            "qoffscreen.dll",
            "qsvg.dll",
            "qsvgicon.dll",
            "qmodernwindowsstyle.dll",
            "qtbase_pt_BR.qm",
        }
    return not path.name.startswith("opencv_videoio_ffmpeg")


def stage(folder: Path) -> None:
    app = folder / "app"
    with zipfile.ZipFile(CACHE / "python.zip") as python:
        python.extractall(app)
    for name in LOCK["wheels"]:
        with zipfile.ZipFile(CACHE / "wheels" / name) as wheel:
            for member in wheel.namelist():
                if needed(member):
                    wheel.extract(member, app)
    # Resolve the MSVC runtime for extensions outside the Qt package too.
    for library in (app / "PySide6").glob("msvcp*.dll"):
        shutil.copyfile(library, app / library.name)
    with zipfile.ZipFile(CACHE / "firebird.zip") as client:
        for member in (
            "fbclient.dll",
            "firebird.msg",
            "zlib1.dll",
            "IDPLicense.txt",
            "IPLicense.txt",
            "plugins/chacha.dll",
            "plugins/srp.dll",
            "plugins/legacy_auth.dll",
        ):
            client.extract(member, app / "client")
    ocr = app / "ocr"
    setup = next(name for name in LOCK["native"] if name.endswith(".exe"))
    subprocess.run(
        [
            os.environ.get("SEVENZIP", "7z"),
            "x",
            str(CACHE / setup),
            f"-o{ocr}",
            "tesseract.exe",
            "*.dll",
            "tessdata/configs/tsv",
        ],
        check=True,
    )
    shutil.copyfile(CACHE / "por.traineddata", ocr / "tessdata/por.traineddata")
    for rel in (HERE / "modules.txt").read_text().splitlines():
        source = ROOT / "src/prontuarios" / rel
        if (
            source.is_symlink()
            or source.suffix != ".py"
            or not source.resolve().is_relative_to(ROOT / "src/prontuarios")
        ):
            raise ValueError("Módulo inválido")
        target = app / "prontuarios" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    logo = Path("prontuarios/presentation/logo.png")
    shutil.copyfile(ROOT / "src" / logo, app / logo)
    shutil.copyfile(HERE / "same.ico", app / "same.ico")
    shutil.copyfile(HERE / "iniciar.py", app / "iniciar.py")
    for name in LOCK["native"]:
        if name.endswith(".txt"):
            shutil.copyfile(CACHE / name, app / name)
    for name in ("AVISOS.txt", "windows.lock.json"):
        shutil.copyfile(HERE / name, app / name)
    for required in (
        "pythonw.exe",
        "client/fbclient.dll",
        "client/plugins/legacy_auth.dll",
        "fdb/fbcore.py",
        "ocr/tesseract.exe",
        "ocr/tessdata/configs/tsv",
        "PySide6/plugins/platforms/qwindows.dll",
        "PySide6/Qt6Pdf.dll",
        "PySide6/QtPdfWidgets.pyd",
    ):
        if not (app / required).is_file():
            raise ValueError(f"Componente ausente no pacote: {required}")


def inventory(app: Path) -> str:
    lines = []
    for path in sorted(app.rglob("*")):
        if path.is_dir():
            continue
        if (
            path.suffix.lower() in FORBIDDEN
            or path.name.startswith(".env")
            or ".sqlite-" in path.name
            or path.is_symlink()
        ):
            raise ValueError("Arquivo proibido na distribuição")
        lines.append(f"{sha256(path)}  {path.relative_to(app).as_posix()}\n")
    return "".join(lines)


def build() -> None:
    dependencies()
    DIST.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=CACHE) as temp:
        folder = Path(temp)
        stage(folder)
        app = folder / "app"
        (app / "manifest.sha256").write_text(inventory(app), encoding="utf-8")
        with (folder / "remove.nsh").open("w", encoding="utf-8-sig") as script:
            for path in sorted(app.rglob("*"), reverse=True):
                command = "RMDir" if path.is_dir() else "Delete"
                rel = (
                    str(path.relative_to(folder))
                    .replace("/", chr(92))
                    .replace("$", "$$")
                )
                script.write(f'{command} "$INSTDIR\\{rel}"\n')
        shutil.copyfile(HERE / "setup.nsi", folder / "setup.nsi")
        subprocess.run(
            [
                os.environ.get("MAKENSIS", "makensis"),
                f"-DVERSION={VERSION}",
                f"-DPUBLISHER={PUBLISHER}",
                f"-DAUTHOR={AUTHOR}",
                "setup.nsi",
            ],
            cwd=folder,
            check=True,
        )
        output = DIST / f"{NAME}.exe"
        (folder / "SAME-digital.exe").replace(output)
        shutil.copyfile(app / "manifest.sha256", DIST / f"{NAME}.manifest.sha256")
        output.with_suffix(".exe.sha256").write_text(
            f"{sha256(output)}  {output.name}\n"
        )
        print(output)


if __name__ == "__main__":
    build()
