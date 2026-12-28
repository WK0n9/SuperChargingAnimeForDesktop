"""Read Linux power supplies and deliver debounced changes on the GLib main loop."""

from dataclasses import dataclass
from pathlib import Path
import socket
import time

SYSFS = Path("/sys/class/power_supply")
DEBOUNCE = 0.30
NETLINK_KOBJECT_UEVENT = 15


@dataclass(frozen=True)
class PowerState:
    connected: bool = False
    percent: int | None = None
    watts: float | None = None
    charging: bool = False


def _read(node, name):
    try:
        return (node / name).read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def _number(node, name):
    try:
        return int(_read(node, name))
    except ValueError:
        return None


def _power_now(node):
    value = _number(node, "power_now")
    return abs(value) / 1_000_000 if value else 0.0


def _voltage_current(node):
    voltage = _number(node, "voltage_now")
    current = _number(node, "current_now")
    return voltage * abs(current) / 1_000_000_000_000 if voltage and current else 0.0


def read_power(root=SYSFS):
    try:
        nodes = sorted(Path(root).iterdir())
    except OSError:
        return PowerState()

    batteries, inputs = [], []
    for node in nodes:
        kind = _read(node, "type")
        if not kind or _read(node, "scope") == "Device":
            continue
        if kind == "Battery":
            if _number(node, "present") != 0:
                batteries.append(node)
        else:
            online = _number(node, "online")
            if online in (0, 1):
                inputs.append((node, online))

    active_batteries = [node for node in batteries if _read(node, "status") == "Charging"]
    charging = bool(active_batteries)
    online_inputs = [node for node, online in inputs if online]
    connected = bool(online_inputs) if inputs else charging

    capacities = [
        percent for node in batteries if (percent := _number(node, "capacity")) is not None
        and 0 <= percent <= 100
    ]
    percent = round(sum(capacities) / len(capacities)) if capacities else None
    watts = None
    if connected:
        measured = active_batteries or [
            node for node in batteries if _read(node, "status") in ("Full", "Not charging")
        ]
        watts = sum(_power_now(node) for node in measured)
        if not watts:
            # An AC indicator and a USB-PD port can describe the same adapter.
            watts = max(
                (_power_now(node) or _voltage_current(node) for node in online_inputs),
                default=0.0,
            )
        if not watts:
            watts = sum(_voltage_current(node) for node in active_batteries)
    return PowerState(connected, percent, watts or None, charging and connected)


class ConnectionDebouncer:
    """Confirm a plug-in after a stable interval and deliver unplug immediately."""

    def __init__(self, connected, delay=DEBOUNCE):
        self.connected = connected
        self.delay = delay
        self.deadline = None

    def update(self, connected, now):
        if connected == self.connected:
            self.deadline = None
            return None
        if connected:
            if self.deadline is None:
                self.deadline = now + self.delay
            if now < self.deadline:
                return None
        self.connected = connected
        self.deadline = None
        return connected


def is_power_event(payload):
    return b"SUBSYSTEM=power_supply" in payload.split(b"\0")


class PowerMonitor:
    def __init__(self, on_change, on_edge, root=SYSFS):
        from gi.repository import GLib

        self.glib = GLib
        self.root = root
        self.on_change = on_change
        self.on_edge = on_edge
        self.state = read_power(root)
        self.debouncer = ConnectionDebouncer(self.state.connected)
        self.socket = None
        self.watch = self.poll = self.confirm = 0

    def start(self):
        if self.poll:
            return
        glib = self.glib
        try:
            self.socket = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_KOBJECT_UEVENT)
            self.socket.setblocking(False)
            self.socket.bind((0, 1))
            self.watch = glib.io_add_watch(
                self.socket.fileno(), glib.PRIORITY_DEFAULT,
                glib.IO_IN | glib.IO_HUP | glib.IO_ERR | glib.IO_NVAL, self._on_event,
            )
        except OSError:
            self._close_socket()
        self.poll = glib.timeout_add(2000 if self.watch else 500, self._poll)
        self.refresh()

    def _on_event(self, _fd, condition):
        glib = self.glib
        if condition & (glib.IO_HUP | glib.IO_ERR | glib.IO_NVAL):
            return self._fallback()
        try:
            # Bound each dispatch so other events on the main loop can run.
            for _ in range(64):
                try:
                    payload, sender = self.socket.recvfrom(16384)
                except BlockingIOError:
                    break
                if sender[0] == 0 and is_power_event(payload):
                    self.refresh()
        except OSError:
            return self._fallback()
        return True

    def _fallback(self):
        self.watch = 0
        self._close_socket()
        if self.poll:
            self.glib.source_remove(self.poll)
        self.poll = self.glib.timeout_add(500, self._poll)
        self.refresh()
        return False

    def _poll(self):
        self.refresh()
        return True

    def _confirm(self):
        self.confirm = 0
        self.refresh()
        return False

    def refresh(self):
        state = read_power(self.root)
        now = time.monotonic()
        edge = self.debouncer.update(state.connected, now)
        deadline = self.debouncer.deadline
        if deadline is None and self.confirm:
            self.glib.source_remove(self.confirm)
            self.confirm = 0
        elif deadline is not None and not self.confirm:
            milliseconds = max(1, int((deadline - now) * 1000 + 1))
            self.confirm = self.glib.timeout_add(milliseconds, self._confirm)
        if state != self.state:
            self.state = state
            self.on_change(state)
        if edge is not None:
            self.on_edge(edge)

    def _close_socket(self):
        if self.socket is not None:
            self.socket.close()
            self.socket = None

    def stop(self):
        for source in (self.watch, self.poll, self.confirm):
            if source:
                self.glib.source_remove(source)
        self.watch = self.poll = self.confirm = 0
        self._close_socket()
