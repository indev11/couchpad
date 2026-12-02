import os
import subprocess
import sys
from pathlib import Path

LNK_NAME = "PC Remote.lnk"
AGENT_DIR = Path(__file__).resolve().parents[1]


def startup_dir() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _pythonw() -> str:
    w = Path(sys.executable).with_name("pythonw.exe")
    return str(w if w.exists() else sys.executable)


def _q(s: str) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def enable(folder: Path | None = None, run=subprocess.run) -> None:
    folder = Path(folder or startup_dir())
    folder.mkdir(parents=True, exist_ok=True)
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _q(folder / LNK_NAME) + "); "
        "$s.TargetPath = " + _q(_pythonw()) + "; "
        "$s.Arguments = '-m pcremote'; "
        "$s.WorkingDirectory = " + _q(AGENT_DIR) + "; "
        "$s.Save()"
    )
    run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True, capture_output=True)


def disable(folder: Path | None = None) -> None:
    (Path(folder or startup_dir()) / LNK_NAME).unlink(missing_ok=True)


def is_enabled(folder: Path | None = None) -> bool:
    return (Path(folder or startup_dir()) / LNK_NAME).exists()
