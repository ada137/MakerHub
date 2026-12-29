"""Two entry points sharing one audited dependency graph and one runtime folder."""

from pathlib import Path
import sys
import tomllib

from PyInstaller.utils.win32 import versioninfo as vi

here = Path(SPECPATH)
root = here.parent
src = root / "src"
package = src / "makerhub"
config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
base_version = config["project"]["version"]
beta = config["tool"]["makerhub"]["beta"]
version = f"{base_version}-beta.{beta}"
numbers = (*map(int, base_version.split(".")), beta)
icon = Path(workpath) / "MakerHub.ico"
sys.path.insert(0, str(here))
from artwork import draw_icon
draw_icon(icon)

migrations = package / "storage" / "migrations"
data = [(str(icon), ".")]
for file in [migrations / "env.py", *(migrations / "versions").glob("[0-9]*.py")]:
    data.append((str(file), file.parent.relative_to(src).as_posix()))

main = package / "__main__.py"
worker = package / "integrations" / "preview_worker.py"
a = Analysis(
    [str(main), str(worker)], pathex=[str(src)], datas=data,
    hiddenimports=["sqlalchemy.dialects.sqlite.pysqlite", "qrcode.image.pil"],
    excludes=["tkinter", "pytest", "setuptools", "PySide6.QtWebEngineCore",
              "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick"],
)
# Qt Widgets uses the Windows input method. Do not collect the alternative
# Virtual Keyboard plugin or its QML/Quick stack. No TLS or TUIO plugins.
def needed(name):
    p = Path(name)
    # Windows 11 always uses the system Universal CRT.
    if p.name.lower() == "ucrtbase.dll" or p.name.lower().startswith("api-ms-win-"):
        return False
    if p.name.startswith(("Qt6Qml", "Qt6Quick", "Qt6VirtualKeyboard")):
        return False
    if "plugins" in p.parts:
        return p.parent.name in {"iconengines", "imageformats", "styles", "platforms"}
    return True


a.binaries = [entry for entry in a.binaries if needed(entry[0])]
a.datas = [entry for entry in a.datas if "translations" not in Path(entry[0]).parts
           and not Path(entry[0]).as_posix().startswith("trimesh/resources/templates/")]
pyz = PYZ(a.pure)
hooks = [entry for entry in a.scripts if Path(entry[1]) not in (main, worker)]
assert len(hooks) == len(a.scripts) - 2


def executable(name, script, console):
    values = {"FileDescription": name, "FileVersion": version, "ProductName": "MakerHub",
              "ProductVersion": version, "OriginalFilename": name + ".exe",
              "LegalCopyright": "Copyright (C) 2026 ada137 and MakerHub contributors. GPL-3.0-only."}
    info = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers, fileType=1),
        kids=[vi.StringFileInfo([vi.StringTable("040904B0", [
            vi.StringStruct(k, v) for k, v in values.items()
        ])]), vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])],
    )
    scripts = [*hooks, (script.stem, str(script), "PYSOURCE")]
    return EXE(pyz, scripts, [], name=name, exclude_binaries=True, console=console,
               icon=str(icon), version=info, upx=False)


app = executable("MakerHub", main, False)
preview = executable("MakerHubPreview", worker, True)
# Only for testing the same frozen modules. Never include this in COLLECT or the ZIP.
executable("MakerHubCheck", here / "verify_runtime.py", True)
bundle = COLLECT(app, preview, a.binaries, a.datas, name="MakerHub", upx=False)
