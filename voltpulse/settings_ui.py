"""GTK settings and live power readout."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from . import THEMES, autostart
from .config import Config, PRESETS, QUALITY_LABELS
from .icons import set_window_icon

CSS = b"""
.voltpulse { background: #10141d; color: #eaf2fe; }
.voltpulse scrolledwindow viewport { background: #10141d; }
.voltpulse headerbar {
  background: #151c29; color: #eef5ff; box-shadow: none; border-bottom: 1px solid #263245;
}
.voltpulse .hero { font-size: 27px; font-weight: 700; }
.voltpulse .subtitle { color: #9aabc2; }
.voltpulse .section-title { font-size: 15px; font-weight: 700; color: #f1f6ff; }
.voltpulse .card { background: #182131; border: 1px solid #27354b; border-radius: 13px; }
.voltpulse separator { background: #29364a; min-height: 1px; }
.voltpulse entry, .voltpulse button, .voltpulse spinbutton, .voltpulse combobox button {
  background: #101925; background-image: none; color: #eaf2fe; border: 1px solid #33455f;
  border-radius: 7px; box-shadow: none; min-height: 29px;
}
.voltpulse entry:focus, .voltpulse button:focus, .voltpulse button:hover { border-color: #66d9ec; }
.voltpulse .preview {
  font-weight: 700; padding: 5px 16px; background: #94edfa; color: #102532; border-color: #94edfa;
}
.voltpulse .preview:hover { background: #c0f7ff; }
.voltpulse .power { color: #99ebfa; font-weight: 700; }
.voltpulse .error { color: #ffb0bd; }
"""


class Settings:
    def __init__(self, config, state, save, preview, set_autostart=autostart.set_enabled):
        self.save = save
        self.preview = preview
        self.set_autostart = set_autostart
        self.pending = 0
        self.updating = True

        self.window = Gtk.Window(title="VoltPulse · 超能充能")
        set_window_icon(self.window, Gtk)
        self.window.set_default_size(700, 765)
        self.window.get_style_context().add_class("voltpulse")
        self.window.connect("delete-event", self._before_close)
        header = Gtk.HeaderBar(title="VoltPulse · 超能充能", show_close_button=True)
        self.window.set_titlebar(header)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.window.connect("destroy", lambda *_: Gtk.StyleContext.remove_provider_for_screen(
            self.window.get_screen(), provider
        ))

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.window.add(scroll)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        self._margin(content, 22)
        scroll.add(content)

        top = Gtk.Box(spacing=14)
        content.pack_start(top, False, False, 0)
        title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title.pack_start(self._label("超能充能", "hero"), False, False, 0)
        title.pack_start(self._label("Linux 桌面充电动画", "subtitle"), False, False, 0)
        top.pack_start(title, True, True, 0)
        preview_button = Gtk.Button(label="立即预览动画")
        preview_button.set_valign(Gtk.Align.CENTER)
        preview_button.get_style_context().add_class("preview")
        preview_button.connect("clicked", self._on_preview)
        top.pack_end(preview_button, False, False, 0)

        power = self._card(content, "实时电源状态")
        self.power_label = self._label("", "power")
        self.power_label.set_selectable(True)
        power.pack_start(self.power_label, False, False, 0)

        animation = self._card(content, "动画与显示")
        self.theme = Gtk.ComboBoxText()
        for key, name in THEMES.items():
            self.theme.append(key, name)
        self._row(animation, "主题", self.theme)
        self.quality = Gtk.ComboBoxText()
        for key, name in QUALITY_LABELS.items():
            self.quality.append(key, name)
        self._row(animation, "渲染清晰度", self.quality)
        self.duration = Gtk.SpinButton.new_with_range(2.0, 15.0, 0.1)
        self.duration.set_digits(1)
        self.duration.set_value(Config().duration)
        self.continuous = Gtk.CheckButton(label="持续显示")
        duration_options = Gtk.Box(spacing=10)
        duration_options.pack_start(self.duration, False, False, 0)
        duration_options.pack_start(self.continuous, False, False, 0)
        self._row(animation, "显示时长（秒）", duration_options)
        self.opacity = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.5, 1.0, 0.01)
        self.opacity.set_digits(2)
        self.opacity.set_size_request(210, -1)
        self._row(animation, "背景遮罩", self.opacity)
        self.all_monitors = Gtk.Switch()
        self._row(animation, "在所有显示器上播放", self.all_monitors)
        self.dismiss_on_input = Gtk.Switch()
        self._row(animation, "点击、Esc 或空格键关闭", self.dismiss_on_input)

        captions = self._card(content, "环下双语文案")
        self.preset = Gtk.ComboBoxText()
        for name, _, _ in PRESETS:
            self.preset.append_text(name)
        self.preset.connect("changed", self._select_preset)
        restore = Gtk.Button(label="恢复默认")
        restore.connect("clicked", self._restore_caption)
        preset_options = Gtk.Box(spacing=8)
        preset_options.pack_start(self.preset, False, False, 0)
        preset_options.pack_start(restore, False, False, 0)
        self._row(captions, "文案预设", preset_options)
        self.text_zh, self.show_zh, self.size_zh = self._language(captions, "中文", 12, 52)
        self.text_en, self.show_en, self.size_en = self._language(captions, "English", 10, 38)

        startup = self._card(content, "会话")
        self.auto = Gtk.Switch()
        self.auto.set_active(autostart.enabled())
        self.autostart_handler = self.auto.connect("notify::active", self._on_autostart)
        self._row(startup, "登录时启动后台守护进程", self.auto)
        self.show_tray = Gtk.Switch()
        self._row(startup, "显示菜单栏／托盘图标", self.show_tray)

        self.feedback = self._label("", "error")
        self.feedback.set_line_wrap(True)
        self.feedback.set_no_show_all(True)
        content.pack_start(self.feedback, False, False, 0)

        for widget, event in (
            (self.theme, "changed"), (self.quality, "changed"), (self.duration, "value-changed"),
            (self.continuous, "toggled"), (self.opacity, "value-changed"),
            (self.text_zh, "changed"), (self.text_en, "changed"),
            (self.size_zh, "value-changed"), (self.size_en, "value-changed"),
            (self.show_zh, "notify::active"), (self.show_en, "notify::active"),
            (self.all_monitors, "notify::active"), (self.dismiss_on_input, "notify::active"),
            (self.show_tray, "notify::active"),
        ):
            widget.connect(event, self._changed)
        self.update_config(config)
        self.update_power(state)
        self.window.show_all()

    @staticmethod
    def _label(text, style=None):
        label = Gtk.Label(label=text, xalign=0)
        if style:
            label.get_style_context().add_class(style)
        return label

    @staticmethod
    def _margin(widget, size):
        widget.set_margin_top(size)
        widget.set_margin_bottom(size)
        widget.set_margin_start(size)
        widget.set_margin_end(size)

    def _card(self, parent, title):
        outer = Gtk.Box()
        outer.get_style_context().add_class("card")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._margin(box, 14)
        box.pack_start(self._label(title, "section-title"), False, False, 0)
        outer.pack_start(box, True, True, 0)
        parent.pack_start(outer, False, False, 0)
        return box

    def _row(self, parent, text, control):
        row = Gtk.Box(spacing=12)
        label = self._label(text)
        label.set_mnemonic_widget(control)
        row.pack_start(label, True, True, 0)
        row.pack_end(control, False, False, 0)
        control.set_valign(Gtk.Align.CENTER)
        parent.pack_start(row, False, False, 0)

    def _language(self, parent, name, minimum, maximum):
        options = Gtk.Box(spacing=8)
        show = Gtk.Switch()
        size = Gtk.SpinButton.new_with_range(minimum, maximum, 1)
        options.pack_start(self._label("显示", "subtitle"), False, False, 0)
        options.pack_start(show, False, False, 0)
        options.pack_start(self._label("字号", "subtitle"), False, False, 0)
        options.pack_start(size, False, False, 0)
        self._row(parent, name, options)
        text = Gtk.Entry(placeholder_text=name)
        text.get_accessible().set_name(name)
        parent.pack_start(text, False, False, 0)
        return text, show, size

    def _read(self):
        return Config(
            theme=self.theme.get_active_id(),
            quality=self.quality.get_active_id(),
            show_tray=self.show_tray.get_active(),
            duration=0 if self.continuous.get_active() else self.duration.get_value(),
            opacity=self.opacity.get_value(),
            all_monitors=self.all_monitors.get_active(),
            dismiss_on_input=self.dismiss_on_input.get_active(),
            text_zh=self.text_zh.get_text(), text_en=self.text_en.get_text(),
            show_zh=self.show_zh.get_active(), show_en=self.show_en.get_active(),
            size_zh=self.size_zh.get_value_as_int(), size_en=self.size_en.get_value_as_int(),
        )

    def update_config(self, config):
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        self.updating = True
        self.theme.set_active_id(config.theme)
        self.quality.set_active_id(config.quality)
        self.show_tray.set_active(config.show_tray)
        self.continuous.set_active(config.duration == 0)
        if config.duration:
            self.duration.set_value(config.duration)
        self.duration.set_sensitive(config.duration != 0)
        self.opacity.set_value(config.opacity)
        self.all_monitors.set_active(config.all_monitors)
        self.dismiss_on_input.set_active(config.dismiss_on_input)
        for entry, switch, size, value, visible, points in (
            (self.text_zh, self.show_zh, self.size_zh, config.text_zh, config.show_zh, config.size_zh),
            (self.text_en, self.show_en, self.size_en, config.text_en, config.show_en, config.size_en),
        ):
            if entry.get_text() != value:
                entry.set_text(value)
            switch.set_active(visible)
            size.set_value(points)
        self._sync_preset()
        self.auto.set_active(autostart.enabled())
        self.updating = False

    def update_power(self, state):
        percent = "电池未知" if state.percent is None else f"电量 {state.percent}%"
        watts = f"约 {state.watts:g} W" if state.watts else ""
        charge = ("充电中" if state.charging else "电源已接通") if state.connected else "外接电源未接通"
        self.power_label.set_text("  ·  ".join(part for part in (charge, percent, watts) if part))

    def _error(self, message=""):
        self.feedback.set_text(message)
        self.feedback.set_visible(bool(message))

    def _changed(self, *_args):
        if self.updating:
            return
        self.duration.set_sensitive(not self.continuous.get_active())
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(180, self._save)

    def _save(self):
        self.pending = 0
        try:
            self.save(self._read())
            self._error()
        except (OSError, ValueError) as error:
            self._error(f"无法保存设置。{error}")
        return False

    def finish_edit(self):
        if self.pending:
            GLib.source_remove(self.pending)
            self._save()

    def _before_close(self, *_args):
        self.finish_edit()
        return False

    def _on_preview(self, *_args):
        self.finish_edit()
        try:
            self.preview()
        except (OSError, RuntimeError) as error:
            self._error(f"无法预览动画。{error}")

    def update_autostart(self):
        self.auto.handler_block(self.autostart_handler)
        try:
            self.auto.set_active(autostart.enabled())
        finally:
            self.auto.handler_unblock(self.autostart_handler)

    def _on_autostart(self, *_args):
        if self.updating:
            return
        try:
            self.set_autostart(self.auto.get_active())
            self._error()
        except OSError as error:
            self.updating = True
            self.auto.set_active(autostart.enabled())
            self.updating = False
            self._error(f"无法修改自动启动。{error}")

    def _sync_preset(self):
        selected = (self.text_zh.get_text(), self.text_en.get_text())
        index = next((index for index, (_, zh, en) in enumerate(PRESETS) if (zh, en) == selected), -1)
        self.preset.set_active(index)

    def _select_preset(self, combo):
        index = combo.get_active()
        if not self.updating and index >= 0:
            _, zh, en = PRESETS[index]
            self.text_zh.set_text(zh)
            self.text_en.set_text(en)

    def _restore_caption(self, *_args):
        defaults = Config()
        self.text_zh.set_text(defaults.text_zh)
        self.text_en.set_text(defaults.text_en)
        self.show_zh.set_active(defaults.show_zh)
        self.show_en.set_active(defaults.show_en)
        self.size_zh.set_value(defaults.size_zh)
        self.size_en.set_value(defaults.size_en)
