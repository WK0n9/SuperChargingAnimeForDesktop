import tempfile
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from gi.repository import GLib

from voltpulse import THEMES, autostart
from voltpulse.config import Config
from voltpulse.power import PowerState
from voltpulse.tray import (
    AUTOSTART, PREVIEW, QUIT, SETTINGS, STATUS, THEME_ITEMS, THEME_MENU,
    StatusNotifierBackend, Tray, _icon_pixmap, build_menu,
)


class TrayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        settings = patch.dict("os.environ", {"XDG_CONFIG_HOME": directory.name})
        settings.start()
        self.addCleanup(settings.stop)
        self.config = Config()
        self.state = PowerState(True, 96, 15, False)

    def _tray(self):
        self.preview, self.settings, self.theme, self.quit = (Mock() for _ in range(4))
        return Tray(None, self.config, self.state, preview=self.preview, settings=self.settings,
                    theme=self.theme, startup=autostart.set_enabled, quit_daemon=self.quit)

    def test_menu_serializes_readonly_status_radio_and_startup(self):
        menu = build_menu(self.state, "emerald_liquid", True)
        entries = {entry.id: entry for entry in menu.walk()}
        self.assertEqual(entries[STATUS].label, "⚡ 96% · 电源已接通 (15W)")
        self.assertFalse(entries[STATUS].enabled)
        self.assertTrue(entries[AUTOSTART].checked)
        radios = entries[THEME_MENU].children
        self.assertEqual([entry.label for entry in radios], list(THEMES.values()))
        self.assertEqual([entry.checked for entry in radios], [False, True, False])
        serialized = GLib.Variant("(ia{sv}av)", menu.layout(-1, ["label", "enabled"]))
        children = serialized.unpack()[2]
        self.assertEqual(children[0][1]["enabled"], False)
        self.assertEqual(children[2][2][1][1]["label"], THEMES["emerald_liquid"])

    def test_dispatch_and_missing_session_bus(self):
        unavailable = GLib.Error("no session bus")
        with patch("voltpulse.tray.StatusNotifierBackend", side_effect=unavailable):
            tray = self._tray()
        self.assertIsNone(tray.backend)
        for key in (STATUS, PREVIEW, SETTINGS, max(THEME_ITEMS), AUTOSTART, QUIT, 999):
            tray.activate(key)
        self.preview.assert_called_once_with()
        self.settings.assert_called_once_with()
        self.theme.assert_called_once_with("nebula_conduit")
        self.quit.assert_called_once_with()
        self.assertTrue(autostart.enabled())
        tray.update(replace(self.config, theme="nebula_conduit"), PowerState(False, 88, None, False))
        self.assertEqual(tray.menu.children[0].label, "🔋 88% · 电池供电")
        self.assertTrue(tray.menu.children[4].checked)
        tray.close()

    def test_dbus_update_sends_menu_properties_and_tooltip_changes(self):
        backend = object.__new__(StatusNotifierBackend)
        backend.connection = Mock()
        backend.connection.is_closed.return_value = False
        backend.root = build_menu(self.state, self.config.theme, False)
        backend.entries = {entry.id: entry for entry in backend.root.walk()}
        changed = build_menu(PowerState(False, 90), "emerald_liquid", True)
        backend.update(changed)
        calls = backend.connection.emit_signal.call_args_list
        self.assertEqual([call.args[3] for call in calls], ["ItemsPropertiesUpdated", "NewToolTip"])
        properties, removed = calls[0].args[4].unpack()
        self.assertFalse(removed)
        self.assertEqual(dict(properties)[STATUS]["label"], "🔋 90% · 电池供电")
        self.assertEqual(dict(properties)[AUTOSTART]["toggle-state"], 1)

    def test_bundle_includes_argb_pixmap_for_hosts_without_icon_path_lookup(self):
        [(width, height, data)] = _icon_pixmap()
        self.assertEqual((width, height, len(data)), (64, 64, 64 * 64 * 4))
        self.assertIn(0, data[0::4])
        self.assertIn(255, data[0::4])

    def test_wayland_without_a_watcher_avoids_legacy_indicator_backend(self):
        notifier = Mock()
        with (patch("voltpulse.tray.Tray._watcher_connection", return_value=None),
              patch("voltpulse.tray._indicator") as indicator,
              patch("voltpulse.tray.StatusNotifierBackend", return_value=notifier)):
            tray = Tray(object(), self.config, self.state, preview=Mock(), settings=Mock(),
                        theme=Mock(), startup=Mock(), quit_daemon=Mock())
        self.assertIs(tray.backend, notifier)
        indicator.assert_not_called()
        tray.close()
        notifier.close.assert_called_once_with()
