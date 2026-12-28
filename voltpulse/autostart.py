"""XDG desktop-session autostart with optional systemd user supervision."""

import os
from pathlib import Path
import subprocess
import sys

from .config import atomic_write, config_home


def entry_path():
    return config_home() / "autostart" / "voltpulse.desktop"


def enabled():
    return entry_path().is_file()


def launcher():
    return Path(sys.argv[0]).resolve()


def _desktop_executable(path):
    # Exec has separate desktop-entry string, quoting, and field-code expansion rules.
    quoted = str(path).replace("%", "%%")
    for char in ('\\', '"', '`', '$'):
        quoted = quoted.replace(char, '\\' + char)
    return quoted.replace('\\', '\\\\')


def set_enabled(value):
    path = entry_path()
    if not value:
        path.unlink(missing_ok=True)
        return
    executable = _desktop_executable(launcher())
    atomic_write(path, '[Desktop Entry]\nType=Application\nName=VoltPulse\n'
                 'Icon=voltpulse\nComment=Show the VoltPulse animation when external power is connected\n'
                 f'Exec="{executable}" autostart --launch\nTerminal=false\n')


def start_service():
    unit = config_home() / "systemd" / "user" / "voltpulse.service"
    if not unit.is_file():
        return False
    session_vars = [name for name in ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY",
                                     "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
                                     "XDG_CONFIG_HOME", "XDG_DATA_HOME") if name in os.environ]
    try:
        if session_vars:
            subprocess.run(["systemctl", "--user", "import-environment", *session_vars],
                           check=True, timeout=3, capture_output=True)
        subprocess.run(["systemctl", "--user", "start", "voltpulse.service"],
                       check=True, timeout=5, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return True
