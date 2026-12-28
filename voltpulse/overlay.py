"""One synchronized GTK overlay surface per selected monitor."""

from dataclasses import replace
import logging
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from .icons import set_window_icon
from .themes import EffectsPlane, animation_progress, render
from .themes.common import release_surfaces
from .themes.energy import clear_surfaces
from .presenter import Presenter
from .render_stats import FrameStats, SoftwareResolution
from .x11_gl import FrameScene, X11Presenter

try:
    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11
except (ValueError, ImportError):
    GdkX11 = None

try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):
    GtkLayerShell = None


class Overlay:
    def __init__(self, on_close, config, state, theme=None):
        self.on_close = on_close
        self.config = config
        self.state = state
        self.theme = theme
        self.display = Gdk.Display.get_default()
        self.screen = self.display.get_default_screen()
        self.is_x11 = GdkX11 is not None and isinstance(self.display, GdkX11.X11Display)
        self.composited_signal = (
            self.screen.connect("composited-changed", self._composited_changed) if self.is_x11 else 0
        )
        self.final_stats = None
        self.layer_shell = GtkLayerShell is not None and GtkLayerShell.is_supported()
        self.windows = {}
        self.started_at = GLib.get_monotonic_time() / 1_000_000
        self.fade_at = None
        self.done_source = 0
        self.monitor_signals = [
            self.display.connect(event, self._monitors_changed)
            for event in ("monitor-added", "monitor-removed")
        ]
        self._sync_windows()
        if self.is_x11:
            self.started_at = GLib.get_monotonic_time() / 1_000_000

    @property
    def style(self):
        return replace(self.config, theme=self.theme) if self.theme else self.config

    def _style_for(self, window):
        style = self.style
        return replace(style, opacity=1.0) if window.voltpulse_opaque else style

    def stats(self):
        if self.final_stats is not None:
            return self.final_stats
        result = []
        for window in self.windows.values():
            native = window.voltpulse_native
            if native is not None:
                self._collect_native(window, native)
            phase = native.phase if native is not None else None
            result.append(window.voltpulse_stats.snapshot(time.monotonic(), phase))
        return result

    @property
    def fading(self):
        return self.fade_at is not None

    def update(self, config, state):
        monitors_changed = config.all_monitors != self.config.all_monitors
        dismiss_changed = config.dismiss_on_input != self.config.dismiss_on_input
        self.config, self.state = config, state
        if monitors_changed:
            self._sync_windows()
        if dismiss_changed and self.layer_shell:
            for window in self.windows.values():
                self._set_keyboard(window)

    def dismiss(self):
        if self.fade_at is None:
            self.fade_at = GLib.get_monotonic_time() / 1_000_000

    def _set_keyboard(self, window):
        mode = (GtkLayerShell.KeyboardMode.ON_DEMAND if self.config.dismiss_on_input
                else GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_keyboard_mode(window, mode)

    def _monitors_changed(self, *_args):
        self._sync_windows()

    def _composited_changed(self, _screen):
        # An X11 visual cannot change after realization.
        for window in self.windows.values():
            window.destroy()
        self.windows.clear()
        self._sync_windows()

    def _sync_windows(self):
        monitors = [self.display.get_monitor(index) for index in range(self.display.get_n_monitors())]
        if monitors and not self.config.all_monitors:
            monitors = [self.display.get_primary_monitor() or monitors[0]]
        for monitor in set(self.windows) - set(monitors):
            self.windows.pop(monitor).destroy()
        for monitor in monitors:
            if monitor not in self.windows:
                self.windows[monitor] = self._make_window(monitor)
        if not self.windows and not self.done_source:
            self.done_source = GLib.idle_add(self.close)

    def _make_window(self, monitor):
        window = Gtk.Window(title="VoltPulse")
        set_window_icon(window, Gtk)
        window.set_decorated(False)
        window.set_resizable(False)
        window.set_skip_taskbar_hint(True)
        window.set_skip_pager_hint(True)
        window.set_app_paintable(True)
        screen = window.get_screen()
        window.voltpulse_opaque = self.is_x11 and not screen.is_composited()
        visual = screen.get_system_visual() if window.voltpulse_opaque else screen.get_rgba_visual()
        monitor_index = next(index for index in range(self.display.get_n_monitors())
                             if self.display.get_monitor(index) == monitor)
        window.voltpulse_stats = FrameStats(monitor_index, monitor.get_refresh_rate())
        native = None
        if self.is_x11:
            try:
                native = X11Presenter(screen, monitor.get_refresh_rate())
                visual = native.visual
            except (AttributeError, OSError, RuntimeError, ValueError) as error:
                logging.info("Native X11 GL unavailable, trying GTK GL: %s", error)
        if visual is not None:
            window.set_visual(visual)
        window.voltpulse_native = native
        window.voltpulse_gl_area = None

        if self.layer_shell:
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_namespace(window, "voltpulse")
            GtkLayerShell.set_monitor(window, monitor)
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                         GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
                GtkLayerShell.set_anchor(window, edge, True)
            GtkLayerShell.set_exclusive_zone(window, -1)
            self._set_keyboard(window)
        else:
            window.set_keep_above(True)
            geometry = monitor.get_geometry()
            if self.is_x11:
                window.set_default_size(geometry.width, geometry.height)
            window.move(geometry.x, geometry.y)
            window.fullscreen()
            window.fullscreen_on_monitor(screen, monitor_index)

        window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        if native is None:
            self._attach_renderer(window)
        else:
            window.set_double_buffered(False)
            window.voltpulse_stats.set_backend(native.backend)
            window.voltpulse_native_signals = (
                window.connect("draw", self._draw_native_window),
                window.connect("realize", self._realize_native, native),
                window.connect("unrealize", self._unrealize_native, native),
                window.connect("unmap", self._unmap_native, native),
            )
        window.connect("key-press-event", self._key_press)
        window.connect("button-press-event", self._click)
        window.connect("delete-event", self._delete)
        window.add_tick_callback(self._tick)
        window.show_all()
        return window

    @staticmethod
    def _draw_native_window(_window, _context):
        # GLX owns the front buffer. Consume GTK's expose signal.
        return True

    def _realize_native(self, window, native):
        try:
            native.realize(window)
        except (OSError, RuntimeError, ValueError) as error:
            self._fall_back_native(window, native, error)

    @staticmethod
    def _unrealize_native(_window, native):
        native.close()

    def _fall_back_native(self, window, native, error):
        if window.voltpulse_native is not native:
            return
        logging.info("Native X11 GL failed, trying GTK GL: %s", error)
        window.voltpulse_native = None

        def switch():
            # The unrealize handler owns cleanup if the window closed first.
            if window.get_realized():
                native.close()
                for signal in window.voltpulse_native_signals:
                    window.disconnect(signal)
                window.set_double_buffered(True)
                self._attach_renderer(window)
                if window.voltpulse_gl_area is not None:
                    window.voltpulse_gl_area.show()
                window.queue_draw()
            return False

        GLib.idle_add(switch)

    @staticmethod
    def _unmap_native(_window, native):
        native.publish(None)

    def _collect_native(self, window, native):
        try:
            for frame in native.completed():
                window.voltpulse_stats.record(*frame)
        except (OSError, RuntimeError, ValueError) as error:
            self._fall_back_native(window, native, error)

    def _publish_native(self, window, native):
        self._collect_native(window, native)
        if window.voltpulse_native is native and window.get_mapped():
            native.publish(FrameScene(
                window.get_allocated_width(), window.get_allocated_height(), window.get_scale_factor(),
                self.state, self._style_for(window), self.started_at, self.fade_at,
            ))

    @staticmethod
    def _record_gl(window, presenter, started):
        window.voltpulse_stats.record(started, time.monotonic(), presenter.energy_size,
                                      presenter.renderer, presenter.vendor, presenter.software)

    def _attach_cairo(self, window):
        plane = EffectsPlane()
        plane.software_resolution = SoftwareResolution()
        window.voltpulse_stats.set_backend("cairo")
        window.connect("draw", self._draw, plane)

    def _attach_renderer(self, window):
        try:
            presenter = Presenter()
        except (AttributeError, OSError, RuntimeError, ValueError) as error:
            logging.debug("Using Cairo presentation: %s", error)
            self._attach_cairo(window)
            return
        window.voltpulse_stats.set_backend("gtk-glarea")
        area = Gtk.GLArea()
        area.set_has_alpha(True)
        area.set_auto_render(False)
        area.set_required_version(3, 3)
        area.set_use_es(False)
        area.connect("render", self._render_gl, window, presenter)
        area.connect("realize", self._realize_gl, window)
        area.connect("unrealize", self._unrealize_gl, presenter)
        window.voltpulse_gl_area = area
        window.add(area)

    def _realize_gl(self, area, window):
        area.make_current()
        if error := area.get_error():
            self._fall_back(window, area, error)
        else:
            area.queue_render()

    def _render_gl(self, area, _context, window, presenter):
        if window.voltpulse_gl_area is not area:
            return True
        elapsed, exit_progress = self._progress(GLib.get_monotonic_time() / 1_000_000)
        started = time.monotonic()
        try:
            presenter.draw(area.get_allocated_width(), area.get_allocated_height(),
                           area.get_scale_factor(), elapsed, self.state, self._style_for(window), exit_progress)
            self._record_gl(window, presenter, started)
        except (OSError, RuntimeError, ValueError) as error:
            self._fall_back(window, area, error)
        return True

    def _unrealize_gl(self, area, presenter):
        area.make_current()
        presenter.release(context_current=area.get_error() is None)

    def _fall_back(self, window, area, error):
        if getattr(window, "voltpulse_gl_area", None) is not area:
            return
        logging.info("GTK GL presentation unavailable, using Cairo: %s", error)
        window.voltpulse_gl_area = None

        def switch():
            if window.get_realized() and area.get_parent() is window:
                window.remove(area)
                self._attach_cairo(window)
                window.queue_draw()
            return False

        GLib.idle_add(switch)

    def _delete(self, *_args):
        self.dismiss()
        return True

    def _click(self, *_args):
        if self.config.dismiss_on_input:
            self.dismiss()
            return True
        return False

    def _key_press(self, _window, event):
        if event.keyval in (Gdk.KEY_Escape, Gdk.KEY_space):
            return self._click()
        return False

    def _progress(self, now):
        elapsed, self.fade_at, exit_progress = animation_progress(
            now, self.started_at, self.fade_at, self.config.duration,
        )
        return elapsed, exit_progress

    def _tick(self, window, clock):
        elapsed, exit_progress = self._progress(clock.get_frame_time() / 1_000_000)
        if exit_progress >= 1:
            if not self.done_source:
                self.done_source = GLib.idle_add(self.close)
            return False
        if native := window.voltpulse_native:
            self._publish_native(window, native)
            return True
        frame_number = int((elapsed + 0.002) * 60)
        if getattr(window, "voltpulse_frame", -1) != frame_number:
            window.voltpulse_frame = frame_number
            if area := window.voltpulse_gl_area:
                area.queue_render()
            elif elapsed < 0.45 or exit_progress > 0:
                window.queue_draw()
            else:
                width, height = window.get_allocated_width(), window.get_allocated_height()
                scale = min(width / 740, height / 1080)
                left = max(0, int((width - 1460 * scale) / 2))
                window.queue_draw_area(left, 0, width - 2 * left, height)
        return True

    def _draw(self, window, context, effects_plane):
        elapsed, exit_progress = self._progress(GLib.get_monotonic_time() / 1_000_000)
        started = time.monotonic()
        render(context, window.get_allocated_width(), window.get_allocated_height(),
               elapsed, self.state, self._style_for(window), exit_progress, effects_plane)
        surface = effects_plane.surface
        size = (surface.get_width(), surface.get_height()) if surface is not None else None
        window.voltpulse_stats.record(started, time.monotonic(), size, software=effects_plane.software_resolution)
        return True

    def close(self):
        if self.final_stats is not None:
            return False
        self.final_stats = self.stats()
        if self.composited_signal:
            self.screen.disconnect(self.composited_signal)
            self.composited_signal = 0
        if self.done_source:
            GLib.source_remove(self.done_source)
            self.done_source = 0
        for signal in self.monitor_signals:
            self.display.disconnect(signal)
        self.monitor_signals.clear()
        for window in self.windows.values():
            window.destroy()
        self.windows.clear()
        release_surfaces()
        clear_surfaces()
        self.on_close(self)
        return False
