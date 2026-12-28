"""Command-line entry points. Help and local power status work without GTK."""

import argparse
from dataclasses import asdict
import json
import subprocess
import sys
import time

from . import THEMES
from .config import Config
from . import autostart, ipc
from .power import read_power

OFFLINE = (FileNotFoundError, ConnectionRefusedError)


def _ensure_daemon():
    try:
        ipc.request("status")
        return
    except OFFLINE:
        pass

    process = subprocess.Popen(
        [sys.executable, str(autostart.launcher()), "daemon"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        try:
            ipc.request("status")
            return
        except OFFLINE:
            if process.poll() not in (None, 0):
                break
            time.sleep(0.05)
    raise RuntimeError("Could not start VoltPulse. Run voltpulse-app daemon to see the startup error.")


def _print_render(stats):
    for monitor in stats:
        renderer = monitor["gl_renderer"] or "unavailable"
        size = monitor["energy_size"]
        raster = f"{size[0]}×{size[1]}" if size else "pending"
        frame_time = monitor["mean_frame_ms"]
        timing = f", {frame_time:g} ms/frame submitted" if frame_time is not None else ""
        print(f'Monitor {monitor["monitor"]}  {monitor["backend"]}  {renderer}  '
              f'{monitor["fps"]:g} FPS{timing}, effects {raster}, {monitor["frames"]} frames', flush=True)

        glx = monitor.get("glx")
        if glx:
            fields = []
            if "clock" in glx:
                interval = glx["swap_interval"]
                fields.append(f'{glx["clock"]} clock, interval {interval if interval is not None else "unknown"}')
                for name in ("pace", "fence", "draw", "swap"):
                    fields.append(f'{name} {glx[f"mean_{name}_ms"]:g}/{glx[f"max_{name}_ms"]:g} ms avg/max')
                if glx["fence_skips"]:
                    fields.append(f'{glx["fence_skips"]} fence skips')
            if "busy_phase" in glx:
                fields.append(f'{glx["busy_phase"]} active for {glx["busy_ms"]:g} ms')
            print("  " + ", ".join(fields), flush=True)


def _play_with_stats(command, theme):
    response = ipc.request(command, theme=theme, stats=True)
    if not response or "playback" not in response:
        raise RuntimeError("Restart the VoltPulse daemon to use --stats")
    try:
        while True:
            stats = ipc.request("render-stats", playback=response["playback"])
            _print_render(stats["render"])
            if not stats["active"]:
                break
            time.sleep(1)
    except (KeyboardInterrupt, FileNotFoundError, ConnectionRefusedError):
        pass


def _status(use_json):
    try:
        status = ipc.request("status")
    except OFFLINE:
        status = {**asdict(read_power()), "daemon": False, "theme": Config.load().theme,
                  "overlay": False, "autostart": autostart.enabled()}
    if use_json:
        print(json.dumps(status))
        return
    print("VoltPulse daemon:", "running" if status["daemon"] else "stopped")
    print("External power:", "connected" if status["connected"] else "disconnected")
    print("Battery:", "unavailable" if status["percent"] is None else f'{status["percent"]}%')
    print("Estimated power:", "unavailable" if status["watts"] is None else f'{status["watts"]:g} W')
    print("Charging:", "yes" if status["charging"] else "no")
    print("Theme:", status["theme"])
    print("Overlay:", "visible" if status["overlay"] else "hidden")
    print("Autostart:", "enabled" if status["autostart"] else "disabled")
    _print_render(status.get("render", ()))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="voltpulse-app", description="VoltPulse · 超能充能")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("daemon", help="monitor the power supply in the background")
    for command, help_text in (("preview", "preview an animation with sample readings"),
                               ("test-plug", "simulate a plug-in with sample readings")):
        subparser = commands.add_parser(command, help=help_text)
        subparser.add_argument("--theme", choices=THEMES, help="override the theme for this animation")
        subparser.add_argument("--stats", action="store_true", help="print per-monitor render statistics until playback ends")
    commands.add_parser("settings", help="open the graphical settings")
    status = commands.add_parser("status", help="show the daemon and live power status")
    status.add_argument("--json", action="store_true", help="output machine-readable JSON")
    commands.add_parser("reload", help="reload configuration from disk")
    commands.add_parser("quit", help="stop the background daemon")
    startup = commands.add_parser("autostart", help="manage graphical-session autostart")
    startup_flags = startup.add_mutually_exclusive_group(required=True)
    startup_flags.add_argument("--enable", action="store_true")
    startup_flags.add_argument("--disable", action="store_true")
    startup_flags.add_argument("--launch", action="store_true")
    startup.add_argument("--now", action="store_true", help="launch for this session without changing autostart")
    args = parser.parse_args(argv)
    if args.command == "autostart" and args.now and not args.launch:
        startup.error("--now requires --launch")

    try:
        if args.command == "daemon":
            from .daemon import run
            return run()
        if args.command == "status":
            _status(args.json)
        elif args.command == "autostart":
            if args.launch:
                if (args.now or autostart.enabled()) and not autostart.start_service():
                    _ensure_daemon()
            else:
                autostart.set_enabled(args.enable)
                try:
                    ipc.request("refresh-autostart")
                except OFFLINE:
                    pass
                except RuntimeError as error:
                    # A V1 daemon may still be running when the command is upgraded.
                    if str(error) != "Unknown VoltPulse command":
                        raise
        elif args.command in ("quit", "reload"):
            try:
                ipc.request(args.command)
            except OFFLINE:
                pass
        else:
            _ensure_daemon()
            if args.command == "settings":
                ipc.request("open-settings")
            elif args.stats:
                _play_with_stats(args.command, args.theme)
            else:
                ipc.request(args.command, theme=args.theme)
    except (OSError, RuntimeError, ImportError, ValueError) as error:
        print(f"VoltPulse: {error}", file=sys.stderr)
        return 1
    return 0
