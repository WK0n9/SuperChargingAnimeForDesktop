"""GLib daemon combining power monitoring, overlays, and the settings window."""

from dataclasses import asdict, replace
import logging
import signal

from gi.repository import GLib

from . import THEMES
from . import autostart
from .config import Config
from .ipc import AlreadyRunning, Server
from .power import PowerMonitor, PowerState

DEMO_POWER = PowerState(connected=True, percent=96, watts=65, charging=True)


class Daemon:
    def __init__(self):
        self.loop = GLib.MainLoop()
        self.config = Config.load()
        self.overlay = None
        self.override_power = None
        self.playback_id = None
        self.finished_playback = None
        self.settings = None
        self.tray = None
        self.monitor = PowerMonitor(self._power_changed, self._power_edge)

    def run(self):
        try:
            server = Server(self.handle)
        except AlreadyRunning:
            return 0
        signals = []
        try:
            for sig in (signal.SIGTERM, signal.SIGINT):
                signals.append(GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self._quit))
            self.monitor.start()
            self._sync_tray()
            self.loop.run()
        finally:
            for source in signals:
                GLib.source_remove(source)
            self.monitor.stop()
            if self.tray is not None:
                self.tray.close()
            if self.overlay is not None:
                self.overlay.close()
            if self.settings is not None:
                self.settings.window.destroy()
            server.close()
        return 0

    def _quit(self):
        self.loop.quit()
        return True

    @staticmethod
    def _gtk():
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
        except (ValueError, ImportError) as error:
            raise RuntimeError("GTK 3 and PyGObject are required") from error
        if not Gtk.init_check()[0]:
            raise RuntimeError("Cannot open the desktop display. Start VoltPulse from the graphical session.")
        return Gtk

    def _power_changed(self, state):
        if self.overlay is not None and self.override_power is None:
            self.overlay.update(self.config, state)
        if self.settings is not None:
            self.settings.update_power(state)
        if self.tray is not None:
            self.tray.update(self.config, state)

    def _power_edge(self, connected):
        if connected:
            try:
                self.show_overlay()
            except (RuntimeError, ImportError) as error:
                logging.warning("Could not display charging animation: %s", error)
        elif self.overlay is not None:
            self.overlay.dismiss()

    def _overlay_closed(self, overlay):
        if self.overlay is overlay:
            if self.playback_id is not None:
                self.finished_playback = (self.playback_id, overlay.stats())
            self.playback_id = None
            self.overlay = None
            self.override_power = None

    def show_overlay(self, theme=None, sample=None):
        self._gtk()
        try:
            from .overlay import Overlay
        except (ValueError, ImportError) as error:
            raise RuntimeError(f"Could not load the animation renderer: {error}") from error

        if self.overlay is not None:
            self.overlay.close()
        self.override_power = sample
        self.overlay = Overlay(self._overlay_closed, self.config, sample or self.monitor.state, theme)

    def open_settings(self):
        self._gtk()
        if self.settings is None:
            from .settings_ui import Settings
            self.settings = Settings(self.config, self.monitor.state, self.apply_config,
                                     lambda: self.show_overlay(sample=DEMO_POWER), self.set_autostart)
            self.settings.window.connect("destroy", self._settings_closed)
        self.settings.window.present()

    def _settings_closed(self, _window):
        self.settings = None

    def apply_config(self, config):
        config.save()
        self._update_config(config)

    def _update_config(self, config):
        self.config = config
        if self.overlay is not None:
            self.overlay.update(config, self.override_power or self.monitor.state)
        if self.settings is not None:
            self.settings.update_config(config)
        self._sync_tray()

    def _sync_tray(self):
        if not self.config.show_tray:
            if self.tray is not None:
                self.tray.close()
                self.tray = None
            return
        if self.tray is not None:
            self.tray.update(self.config, self.monitor.state)
            return

        from .tray import Tray

        try:
            gtk = self._gtk()
        except RuntimeError:
            gtk = None
        self.tray = Tray(gtk, self.config, self.monitor.state,
                         preview=lambda: self.show_overlay(sample=DEMO_POWER),
                         settings=self.open_settings, theme=self._select_theme,
                         startup=self.set_autostart, quit_daemon=self._quit)

    def _select_theme(self, theme):
        if self.settings is not None:
            self.settings.finish_edit()
        self.apply_config(replace(self.config, theme=theme))

    def set_autostart(self, value):
        autostart.set_enabled(value)
        self._refresh_autostart()

    def _refresh_autostart(self):
        if self.settings is not None:
            self.settings.update_autostart()
        if self.tray is not None:
            self.tray.update(self.config, self.monitor.state)

    def handle(self, message):
        command = message.get("command")
        if command == "status":
            self.monitor.refresh()
            status = {**asdict(self.monitor.state), "daemon": True, "theme": self.config.theme,
                      "overlay": self.overlay is not None, "autostart": autostart.enabled()}
            if self.overlay is not None:
                status["render"] = self.overlay.stats()
            return status
        if command == "render-stats":
            playback = message.get("playback")
            if self.overlay is not None and self.playback_id is not None and playback == self.playback_id:
                return {"active": True, "render": self.overlay.stats()}
            if self.finished_playback is not None and self.finished_playback[0] == playback:
                return {"active": False, "render": self.finished_playback[1]}
            return {"active": False, "render": []}
        if command in ("preview", "test-plug"):
            theme = message.get("theme")
            if theme is not None and (not isinstance(theme, str) or theme not in THEMES):
                raise ValueError("Unknown animation theme")
            self.show_overlay(theme, DEMO_POWER)
            if message.get("stats") is True:
                self.playback_id = GLib.get_monotonic_time()
                return {"playback": self.playback_id}
        elif command == "open-settings":
            self.open_settings()
        elif command == "reload":
            self._update_config(Config.load())
        elif command == "refresh-autostart":
            self._refresh_autostart()
        elif command == "quit":
            self.loop.quit()
        else:
            raise ValueError("Unknown VoltPulse command")


def run():
    # Older libX11 versions require this before GTK opens its connection.
    from .x11_gl import init_xlib
    try:
        init_xlib()
    except (OSError, RuntimeError) as error:
        logging.debug("Native X11 GL initialization unavailable: %s", error)
    GLib.set_prgname("voltpulse")
    GLib.set_application_name("VoltPulse")
    return Daemon().run()
