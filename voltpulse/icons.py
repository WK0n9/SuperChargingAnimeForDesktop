"""Share the app and tray icon paths between a checkout and a user install."""

from pathlib import Path

ICON_DIR = Path(__file__).resolve().parent.parent / "assets" / "icons"
APP_ICON = "voltpulse"
TRAY_ICON = "voltpulse-tray"


def configure_icon_theme(Gtk):
    theme = Gtk.IconTheme.get_default()
    if theme is not None and str(ICON_DIR) not in theme.get_search_path():
        theme.append_search_path(str(ICON_DIR))
    return theme


def set_window_icon(window, Gtk):
    theme = configure_icon_theme(Gtk)
    if theme is not None and theme.has_icon(APP_ICON):
        window.set_icon_name(APP_ICON)
    else:
        from gi.repository import GLib

        try:
            window.set_icon_from_file(str(ICON_DIR / "png" / "voltpulse-256.png"))
        except GLib.Error:
            window.set_icon_name(APP_ICON)
