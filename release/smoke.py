"""Launch only our own extracted executables with disposable Windows profiles."""

import ctypes as ct
from ctypes import wintypes as win
import json
import os
from pathlib import Path
import shutil
import subprocess
from time import monotonic, sleep


def child_environment(base: Path, scale: str) -> dict[str, str]:
    # Deliberately omit the venv, PYTHON*, Qt plugin paths and developer PATH.
    system = Path(os.environ["SystemRoot"])
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "COMSPEC", "SystemDrive")
           if key in os.environ}
    return {**env, "PATH": os.pathsep.join(map(str, (system / "System32", system))),
            "USERPROFILE": str(base), "TEMP": str(base), "TMP": str(base),
            "LOCALAPPDATA": str(base / "Local"), "APPDATA": str(base / "Roaming"),
            "QT_SCALE_FACTOR": scale}


def visible_window(pid: int) -> int | None:
    user = ct.WinDLL("user32", use_last_error=True)
    windows: list[int] = []

    @ct.WINFUNCTYPE(win.BOOL, win.HWND, win.LPARAM)
    def visit(handle: int, data: int) -> bool:
        owner = win.DWORD()
        hwnd = win.HWND(handle)
        user.GetWindowThreadProcessId(hwnd, ct.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            title = ct.create_unicode_buffer(256)
            user.GetWindowTextW(hwnd, title, len(title))
            if title.value == "MakerHub":
                windows.append(handle)
        return True

    user.EnumWindows(visit, 0)
    return next(iter(windows), None)


def launch(bundle: Path, base: Path, profile: Path, scale: str, *, reopen: bool) -> None:
    log = profile / "makerhub.log"
    offset = log.stat().st_size if log.exists() else 0
    start = monotonic()
    with subprocess.Popen([bundle / "MakerHub.exe", "--profile", profile], cwd=base,
                          env=child_environment(base, scale)) as child:
        try:
            visible = None
            while monotonic() - start < 30 and child.poll() is None:
                hwnd = visible_window(child.pid)
                if hwnd:
                    visible = visible or monotonic() - start
                    events = log.read_bytes()[offset:] if log.exists() else b""
                    if b"action=startup result=ready" in events and (
                            not reopen or b"action=open result=ready" in events):
                        break
                sleep(0.025)
            else:
                raise RuntimeError(f"No ready MakerHub window at scale {scale} (exit {child.poll()})")
            sleep(0.5)
            if visible_window(child.pid) != hwnd:
                raise RuntimeError("The application window disappeared")
            ct.WinDLL("user32").PostMessageW(win.HWND(hwnd), 0x0010, 0, 0)  # WM_CLOSE
            if child.wait(timeout=15):
                raise RuntimeError("Application did not close normally")
        finally:
            if child.poll() is None:
                child.kill()
    settings = json.loads((profile / "settings.json").read_text(encoding="utf-8"))
    if reopen and Path(settings["last"]["root"]) != profile.parent / "Restored":
        raise RuntimeError("Did not reopen the restored sample library")
    print(f"Native window visible in {visible:.3f}s at Qt scale {scale}, reopen={reopen}", flush=True)


def exercise(bundle: Path, base: Path, checker: Path) -> None:
    launch(bundle, base, base / "First run", "1", reopen=False)
    # Install the QA runner only in this throwaway extraction, after testing the actual app.
    runner = bundle / "MakerHubCheck.exe"
    if runner.exists():
        raise ValueError("Unexpected QA runner in distribution")
    shutil.copyfile(checker, runner)
    data = base / "Workshop data"
    subprocess.run([runner, data], cwd=base, env=child_environment(base, "1"), check=True, timeout=180)
    runner.unlink()
    for scale, theme in (("1.5", "light"), ("2", "dark")):
        path = data / "Profile" / "settings.json"
        prefs = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**prefs, "theme": theme}), encoding="utf-8")
        launch(bundle, base, data / "Profile", scale, reopen=True)
        if json.loads(path.read_text(encoding="utf-8"))["theme"] != theme:
            raise RuntimeError("Theme did not survive a restart")
    if (base / "Local" / "MakerHub").exists():
        raise RuntimeError("Launch touched the default profile")
