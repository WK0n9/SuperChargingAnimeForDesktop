"""VoltPulse tray menu, with AppIndicator and direct StatusNotifierItem backends."""

from dataclasses import dataclass
import importlib
import logging

import gi
from gi.repository import Gio, GLib

from . import THEMES, autostart
from .icons import APP_ICON, ICON_DIR, TRAY_ICON, configure_icon_theme

STATUS = 1
PREVIEW = 2
THEME_MENU = 3
SETTINGS = 4
AUTOSTART = 5
SEPARATOR = 6
QUIT = 7
THEME_ITEMS = dict(enumerate(THEMES, start=20))

ITEM_INTERFACE = "org.kde.StatusNotifierItem"
ITEM_PATH = "/StatusNotifierItem"
MENU_INTERFACE = "com.canonical.dbusmenu"
MENU_PATH = "/MenuBar"
WATCHERS = ("org.kde.StatusNotifierWatcher", "org.freedesktop.StatusNotifierWatcher")

ITEM_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="u" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
    <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
    <method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
    <method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
    <signal name="NewIcon"/>
    <signal name="NewToolTip"/>
  </interface>
</node>
"""

MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
      <arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" direction="in"/><arg type="as" direction="in"/><arg type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" direction="in"/><arg type="s" direction="in"/>
      <arg type="v" direction="in"/><arg type="u" direction="in"/>
    </method>
    <method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
    <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
    <method name="AboutToShowGroup">
      <arg type="ai" direction="in"/><arg type="ai" direction="out"/><arg type="ai" direction="out"/>
    </method>
    <signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
    <signal name="ItemsPropertiesUpdated"><arg type="a(ia{sv})"/><arg type="a(ias)"/></signal>
  </interface>
</node>
"""


@dataclass(frozen=True)
class Entry:
    id: int
    label: str = ""
    enabled: bool = True
    toggle: str = ""
    checked: bool = False
    children: tuple = ()
    separator: bool = False

    def properties(self, names):
        result = {"enabled": GLib.Variant("b", self.enabled),
                  "visible": GLib.Variant("b", True)}
        if self.label:
            result["label"] = GLib.Variant("s", self.label)
        if self.separator:
            result["type"] = GLib.Variant("s", "separator")
        if self.children:
            result["children-display"] = GLib.Variant("s", "submenu")
        if self.toggle:
            result["toggle-type"] = GLib.Variant("s", self.toggle)
            result["toggle-state"] = GLib.Variant("i", int(self.checked))
        return {key: value for key, value in result.items() if not names or key in names}

    def layout(self, depth, properties):
        children = [] if depth == 0 else [
            GLib.Variant("(ia{sv}av)", child.layout(depth - 1, properties)) for child in self.children
        ]
        return self.id, self.properties(properties), children

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


def power_label(state):
    charge = ("充电中" if state.charging else "电源已接通") if state.connected else "电池供电"
    icon = "⚡" if state.connected else "🔋"
    percent = "电量未知" if state.percent is None else f"{state.percent}%"
    watts = f" ({state.watts:g}W)" if state.connected and state.watts is not None else ""
    return f"{icon} {percent} · {charge}{watts}"


def build_menu(state, theme, startup):
    return Entry(0, children=(
        Entry(STATUS, power_label(state), enabled=False),
        Entry(PREVIEW, "立即预览动画"),
        Entry(THEME_MENU, "切换主题", children=tuple(
            Entry(number, THEMES[key], toggle="radio", checked=theme == key)
            for number, key in THEME_ITEMS.items()
        )),
        Entry(SETTINGS, "打开设置…"),
        Entry(AUTOSTART, "登录时自动启动", toggle="checkmark", checked=startup),
        Entry(SEPARATOR, separator=True),
        Entry(QUIT, "退出 VoltPulse"),
    ))


def _indicator(Gtk, menu, activate):
    if Gtk is None:
        return None
    icon_theme = configure_icon_theme(Gtk)
    icon = (TRAY_ICON if icon_theme is not None and icon_theme.has_icon(TRAY_ICON)
            else str(ICON_DIR / f"{TRAY_ICON}.svg"))
    for namespace in ("AyatanaAppIndicator3", "AppIndicator3"):
        try:
            gi.require_version(namespace, "0.1")
            api = importlib.import_module(f"gi.repository.{namespace}")
            return IndicatorBackend(Gtk, api, menu, activate, icon)
        except (ValueError, ImportError, AttributeError, TypeError, RuntimeError, GLib.Error) as error:
            logging.debug("VoltPulse tray %s unavailable: %s", namespace, error)
    return None


class IndicatorBackend:
    def __init__(self, Gtk, api, root, activate, icon):
        self.api = api
        self.update_widgets = False
        self.indicator = api.Indicator.new(APP_ICON, icon, api.IndicatorCategory.APPLICATION_STATUS)
        self.indicator.set_title("VoltPulse")
        self.indicator.set_icon_theme_path(str(ICON_DIR))
        self.indicator.set_icon_full(icon, "VoltPulse")
        self.widgets = {}

        def clicked(_widget, entry_id):
            if not self.update_widgets:
                activate(entry_id)

        def make_menu(entries):
            menu = Gtk.Menu()
            group = None
            for entry in entries:
                if entry.separator:
                    widget = Gtk.SeparatorMenuItem()
                elif entry.toggle == "radio":
                    widget = Gtk.RadioMenuItem.new_with_label_from_widget(group, entry.label)
                    group = widget
                    widget.connect("toggled", lambda item, key: clicked(item, key) if item.get_active() else None,
                                   entry.id)
                elif entry.toggle:
                    widget = Gtk.CheckMenuItem(label=entry.label)
                    widget.connect("toggled", clicked, entry.id)
                else:
                    widget = Gtk.MenuItem(label=entry.label)
                    if entry.children:
                        widget.set_submenu(make_menu(entry.children))
                    elif entry.enabled:
                        widget.connect("activate", clicked, entry.id)
                widget.set_sensitive(entry.enabled)
                self.widgets[entry.id] = widget
                menu.append(widget)
            menu.show_all()
            return menu

        self.menu = make_menu(root.children)
        self.update(root)
        self.indicator.set_menu(self.menu)
        self.indicator.set_status(api.IndicatorStatus.ACTIVE)

    def update(self, root):
        self.update_widgets = True
        try:
            for entry in root.walk():
                widget = self.widgets.get(entry.id)
                if widget is None or entry.separator:
                    continue
                if widget.get_label() != entry.label:
                    widget.set_label(entry.label)
                if entry.toggle:
                    widget.set_active(entry.checked)
        finally:
            self.update_widgets = False

    def close(self):
        self.indicator.set_status(self.api.IndicatorStatus.PASSIVE)
        # Let the indicator release its reference before dropping the GTK menu.
        self.indicator = None
        self.widgets.clear()
        self.menu = None


def _icon_pixmap():
    # StatusNotifierItem requires packed network-order ARGB, even on little-endian hosts.
    try:
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf

        pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(ICON_DIR / "png" / "voltpulse-tray-64.png"))
        if not pixbuf.get_has_alpha():
            pixbuf = pixbuf.add_alpha(False, 0, 0, 0)
        width, height = pixbuf.get_width(), pixbuf.get_height()
        row_stride = pixbuf.get_rowstride()
        source = pixbuf.get_pixels()
        rgba = b"".join(source[row * row_stride:row * row_stride + width * 4] for row in range(height))
        argb = bytearray(len(rgba))
        argb[0::4], argb[1::4], argb[2::4], argb[3::4] = rgba[3::4], rgba[0::4], rgba[1::4], rgba[2::4]
        return [(width, height, bytes(argb))]
    except (ImportError, ValueError, GLib.Error):
        return []


class StatusNotifierBackend:
    def __init__(self, root, activate, connection=None):
        self.own_connection = connection is None
        if self.own_connection:
            address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION)
            flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
            connection = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
            connection.set_exit_on_close(False)
        self.connection = connection
        self.activate = activate
        self.root = root
        self.revision = 1
        self.entries = {entry.id: entry for entry in root.walk()}
        self.pixmap = _icon_pixmap()
        self.objects = []
        self.watchers = []
        self.cancel = Gio.Cancellable()
        try:
            for xml, path, method, prop in (
                (ITEM_XML, ITEM_PATH, self._item_method, self._item_property),
                (MENU_XML, MENU_PATH, self._menu_method, self._menu_property),
            ):
                info = Gio.DBusNodeInfo.new_for_xml(xml)
                self.objects.append(self.connection.register_object(path, info.interfaces[0], method, prop, None))
            for name in WATCHERS:
                self.watchers.append(Gio.bus_watch_name_on_connection(
                    self.connection, name, Gio.BusNameWatcherFlags.NONE, self._register, None
                ))
        except BaseException:
            self.close()
            raise

    def _register(self, connection, name, owner):
        connection.call(owner, "/StatusNotifierWatcher", name, "RegisterStatusNotifierItem",
                        GLib.Variant("(s)", (ITEM_PATH,)), None, Gio.DBusCallFlags.NONE, 1500,
                        self.cancel, self._registered)

    @staticmethod
    def _registered(connection, result):
        try:
            connection.call_finish(result)
        except GLib.Error as error:
            logging.debug("Status notifier host did not accept VoltPulse: %s", error)

    def _item_property(self, _connection, _sender, _path, _interface, name):
        values = {
            "Category": ("s", "ApplicationStatus"), "Id": ("s", APP_ICON), "Title": ("s", "VoltPulse"),
            "Status": ("s", "Active"), "WindowId": ("u", 0), "IconName": ("s", TRAY_ICON),
            "IconPixmap": ("a(iiay)", self.pixmap), "IconThemePath": ("s", str(ICON_DIR)),
            "AttentionIconName": ("s", ""), "OverlayIconName": ("s", ""),
            "AttentionIconPixmap": ("a(iiay)", []), "OverlayIconPixmap": ("a(iiay)", []),
            "ToolTip": ("(sa(iiay)ss)", (TRAY_ICON, self.pixmap, "VoltPulse", self.entries[STATUS].label)),
            "ItemIsMenu": ("b", True), "Menu": ("o", MENU_PATH),
        }
        return GLib.Variant(*values[name]) if name in values else None

    @staticmethod
    def _menu_property(_connection, _sender, _path, _interface, name):
        values = {"Version": ("u", 3), "TextDirection": ("s", "ltr"), "Status": ("s", "normal"),
                  "IconThemePath": ("as", [str(ICON_DIR)])}
        return GLib.Variant(*values[name]) if name in values else None

    def _item_method(self, _connection, _sender, _path, _interface, method, _params, call):
        call.return_value(None)
        if method == "Activate":
            self.activate(SETTINGS)
        elif method == "SecondaryActivate":
            self.activate(PREVIEW)

    def _menu_method(self, _connection, _sender, _path, _interface, method, params, call):
        args = params.unpack()
        try:
            if method == "GetLayout":
                entry_id, depth, properties = args
                layout = self.entries[entry_id].layout(depth, properties)
                result = GLib.Variant("(u(ia{sv}av))", (self.revision, layout))
            elif method == "GetGroupProperties":
                ids, properties = args
                result = GLib.Variant("(a(ia{sv}))", ([
                    (entry.id, entry.properties(properties)) for entry in self.entries.values()
                    if not ids or entry.id in ids
                ],))
            elif method == "GetProperty":
                entry_id, key = args
                result = GLib.Variant("(v)", (self.entries[entry_id].properties([key])[key],))
            elif method == "AboutToShow":
                result = GLib.Variant("(b)", (False,))
            elif method == "AboutToShowGroup":
                result = GLib.Variant("(aiai)", ([], [key for key in args[0] if key not in self.entries]))
            elif method == "Event":
                call.return_value(None)
                if args[1] == "clicked":
                    self.activate(args[0])
                return
            elif method == "EventGroup":
                call.return_value(GLib.Variant("(ai)", ([key for key, *_ in args[0] if key not in self.entries],)))
                for key, event, _, _ in args[0]:
                    if event == "clicked":
                        self.activate(key)
                return
            else:
                call.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)
                return
        except KeyError:
            call.return_dbus_error("org.freedesktop.DBus.Error.InvalidArgs", "Unknown menu item or property")
            return
        call.return_value(result)

    def update(self, root):
        previous = self.entries
        self.root = root
        self.entries = {entry.id: entry for entry in root.walk()}
        changes = [(key, entry.properties([])) for key, entry in self.entries.items()
                   if key and not entry.children and entry != previous.get(key)]
        if changes and not self.connection.is_closed():
            self.connection.emit_signal(None, MENU_PATH, MENU_INTERFACE, "ItemsPropertiesUpdated",
                                        GLib.Variant("(a(ia{sv})a(ias))", (changes, [])))
            if self.entries[STATUS] != previous[STATUS]:
                self.connection.emit_signal(None, ITEM_PATH, ITEM_INTERFACE, "NewToolTip", None)

    def close(self):
        self.cancel.cancel()
        for watch in self.watchers:
            Gio.bus_unwatch_name(watch)
        for handle in self.objects:
            self.connection.unregister_object(handle)
        self.objects.clear()
        self.watchers.clear()
        if self.own_connection and not self.connection.is_closed():
            try:
                self.connection.close_sync(None)
            except GLib.Error as error:
                logging.debug("Could not close the VoltPulse tray bus: %s", error)


class Tray:
    def __init__(self, Gtk, config, state, *, preview, settings, theme, startup, quit_daemon):
        self.preview = preview
        self.settings = settings
        self.select_theme = theme
        self.set_startup = startup
        self.quit = quit_daemon
        self.menu = build_menu(state, config.theme, autostart.enabled())
        self.backend = None
        self.watcher = 0
        # AppIndicator can try to create a legacy GtkStatusIcon with no watcher.
        # The direct D-Bus backend can wait for a host without creating that widget.
        connection = self._watcher_connection() if Gtk is not None else None
        if connection is not None:
            self.backend = _indicator(Gtk, self.menu, self.activate)
            if self.backend is not None:
                self.watcher = Gio.bus_watch_name_on_connection(
                    connection, WATCHERS[0], Gio.BusNameWatcherFlags.NONE, None, self._watcher_lost
                )
        if self.backend is None:
            self._use_notifier()

    @staticmethod
    def _watcher_connection():
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION)
            reply = connection.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                "NameHasOwner", GLib.Variant("(s)", (WATCHERS[0],)), GLib.VariantType.new("(b)"),
                Gio.DBusCallFlags.NONE, 450, None,
            )
            return connection if reply.unpack()[0] else None
        except GLib.Error:
            return None

    def _use_notifier(self):
        try:
            self.backend = StatusNotifierBackend(self.menu, self.activate)
        except (GLib.Error, RuntimeError, TypeError) as error:
            logging.debug("VoltPulse tray unavailable: %s", error)
            self.backend = None

    def _watcher_lost(self, _connection, _name):
        self.close()
        self._use_notifier()

    def activate(self, key):
        try:
            if key == PREVIEW:
                self.preview()
            elif key == SETTINGS:
                self.settings()
            elif key in THEME_ITEMS:
                self.select_theme(THEME_ITEMS[key])
            elif key == AUTOSTART:
                self.set_startup(not autostart.enabled())
            elif key == QUIT:
                self.quit()
        except (OSError, RuntimeError, ValueError) as error:
            logging.warning("VoltPulse tray action failed: %s", error)

    def update(self, config, state):
        menu = build_menu(state, config.theme, autostart.enabled())
        if menu != self.menu:
            self.menu = menu
            if self.backend is not None:
                try:
                    self.backend.update(menu)
                except GLib.Error as error:
                    logging.debug("Could not refresh the VoltPulse tray: %s", error)

    def close(self):
        if self.watcher:
            Gio.bus_unwatch_name(self.watcher)
            self.watcher = 0
        if self.backend is not None:
            self.backend.close()
            self.backend = None
