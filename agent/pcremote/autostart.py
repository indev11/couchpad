import os
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

LNK_NAME = "PC Remote.lnk"
AGENT_DIR = Path(__file__).resolve().parents[1]


def startup_dir() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _q(s: str) -> str:
    return "'" + str(s).replace("'", "''") + "'"


LABEL = "app.couchpad"


def launch_command() -> list[str]:
    """What login should run: the packaged exe itself, or python -m pcremote in dev."""
    return [sys.executable, "--background"] if getattr(sys, "frozen", False) else [sys.executable, "-m", "pcremote"]


def launchagent_plist(cmd: list[str], label: str = LABEL) -> str:
    args = "\n".join(f"    <string>{xml_escape(a)}</string>" for a in cmd)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n<dict>\n'
        f"  <key>Label</key>\n  <string>{xml_escape(label)}</string>\n"
        f"  <key>ProgramArguments</key>\n  <array>\n{args}\n  </array>\n"
        "  <key>RunAtLoad</key>\n  <true/>\n</dict>\n</plist>\n")


def desktop_entry(cmd: list[str]) -> str:
    def q(a):  # Exec quoting per the Desktop Entry spec
        a = a.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
        return f'"{a}"' if any(c in a for c in " \t\"'<>~|&;*?#()") else a
    return ("[Desktop Entry]\nType=Application\nName=Couchpad\nComment=Phone remote for this computer\n"
            f"Exec={' '.join(q(a) for a in cmd)}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def _other_path() -> Path | None:
    """macOS LaunchAgent / Linux autostart file; None on Windows. ponytail: written but never run here."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    if sys.platform != "win32":
        return Path.home() / ".config" / "autostart" / "couchpad.desktop"
    return None


def enable(folder: Path | None = None, run=subprocess.run) -> None:
    other = _other_path() if folder is None else None
    if other is not None:
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text((launchagent_plist if sys.platform == "darwin" else desktop_entry)(launch_command()), encoding="utf-8")
        return
    folder = Path(folder or startup_dir())
    cmd = launch_command()
    folder.mkdir(parents=True, exist_ok=True)
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _q(folder / LNK_NAME) + "); "
        "$s.TargetPath = " + _q(cmd[0]) + "; "
        "$s.Arguments = " + _q(" ".join(cmd[1:])) + "; "
        "$s.WorkingDirectory = " + _q(Path(cmd[0]).parent if getattr(sys, "frozen", False) else AGENT_DIR) + "; "
        "$s.WindowStyle = 7; "  # minimized, but the console (with the PIN) stays reachable
        "$s.Save()"
    )
    run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True, capture_output=True)


def disable(folder: Path | None = None) -> None:
    if folder is None and _other_path() is not None:
        _other_path().unlink(missing_ok=True)
        return
    (Path(folder or startup_dir()) / LNK_NAME).unlink(missing_ok=True)


def is_enabled(folder: Path | None = None) -> bool:
    if folder is None and _other_path() is not None:
        return _other_path().exists()
    return (Path(folder or startup_dir()) / LNK_NAME).exists()
