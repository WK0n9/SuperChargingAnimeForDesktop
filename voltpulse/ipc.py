"""Private Unix socket control protocol with one JSON message per connection."""

import fcntl
import json
import os
from pathlib import Path
import socket
import stat

LIMIT = 8192


class AlreadyRunning(Exception):
    pass


def runtime_dir():
    base = os.environ.get("XDG_RUNTIME_DIR")
    return Path(base) / "voltpulse" if base else Path(f"/tmp/voltpulse-{os.getuid()}")


def request(command, **arguments):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(3.0)
        client.connect(str(runtime_dir() / "control.sock"))
        payload = json.dumps({"command": command, **arguments}).encode()
        client.sendall(payload + b"\n")
        with client.makefile("rb") as stream:
            line = stream.readline(LIMIT + 1)
        if not line.endswith(b"\n") or len(line) > LIMIT:
            raise RuntimeError("Incomplete response from VoltPulse")
        response = json.loads(line)
        if not response.get("ok"):
            raise RuntimeError(response.get("error", "VoltPulse command failed"))
        return response.get("data")


class Server:
    def __init__(self, handle):
        from gi.repository import GLib

        self.glib = GLib
        self.handle = handle
        self.clients = {}
        self.watch = 0
        self.lock = None
        self.listener = None
        self.bound = False
        self.path = runtime_dir() / "control.sock"
        try:
            self._listen()
        except BaseException:
            self.close()
            raise

    def _listen(self):
        directory = self.path.parent
        directory.mkdir(mode=0o700, exist_ok=True)
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise PermissionError(f"Expected a private directory owned by this user: {directory}")
        self.lock = (directory / "daemon.lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise AlreadyRunning from error
        self.path.unlink(missing_ok=True)
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.setblocking(False)
        self.listener.bind(str(self.path))
        self.bound = True
        self.listener.listen(16)
        os.chmod(self.path, 0o600)
        glib = self.glib
        self.watch = glib.io_add_watch(
            self.listener.fileno(), glib.PRIORITY_DEFAULT, glib.IO_IN, self._accept
        )

    def _accept(self, _fd, _condition):
        try:
            connection, _ = self.listener.accept()
        except BlockingIOError:
            return True
        if len(self.clients) >= 16:
            connection.close()
            return True
        connection.setblocking(False)
        glib = self.glib
        watch = glib.io_add_watch(
            connection.fileno(), glib.PRIORITY_DEFAULT, glib.IO_IN | glib.IO_HUP | glib.IO_ERR,
            self._read, connection,
        )
        timeout = glib.timeout_add_seconds(3, self._expire, connection)
        self.clients[connection] = (watch, timeout, bytearray())
        return True

    def _expire(self, connection):
        self._drop(connection, retain_timeout=True)
        return False

    def _drop(self, connection, retain_watch=False, retain_timeout=False):
        watch, timeout, _ = self.clients.pop(connection)
        if not retain_watch:
            self.glib.source_remove(watch)
        if not retain_timeout:
            self.glib.source_remove(timeout)
        connection.close()

    def _read(self, _fd, condition, connection):
        _, _, data = self.clients[connection]
        try:
            part = connection.recv(LIMIT + 1 - len(data))
        except BlockingIOError:
            if not condition & (self.glib.IO_ERR | self.glib.IO_HUP):
                return True
            part = b""
        except OSError:
            part = b""

        data.extend(part)
        if len(data) > LIMIT or b"\n" in data:
            self._reply(connection, data)
        elif part:
            return True
        self._drop(connection, retain_watch=True)
        return False

    def _reply(self, connection, data):
        try:
            if len(data) > LIMIT:
                raise ValueError("Request too large")
            payload = json.loads(data.split(b"\n", 1)[0])
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object")
            response = {"ok": True, "data": self.handle(payload)}
        except (ValueError, RuntimeError, OSError, RecursionError) as error:
            response = {"ok": False, "error": str(error)}
        try:
            connection.sendall(json.dumps(response).encode() + b"\n")
        except OSError:
            pass

    def close(self):
        for connection in list(self.clients):
            self._drop(connection)
        if self.watch:
            self.glib.source_remove(self.watch)
            self.watch = 0
        if self.listener is not None:
            self.listener.close()
            self.listener = None
        if self.bound:
            self.path.unlink(missing_ok=True)
            self.bound = False
        if self.lock is not None:
            self.lock.close()
            self.lock = None
