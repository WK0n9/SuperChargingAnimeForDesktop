"""Per-monitor diagnostics, software quality and native X11 fallback behavior."""

from contextlib import redirect_stdout
import ctypes as ct
from dataclasses import replace
import io
from threading import Condition
import unittest
from unittest.mock import Mock, patch

from voltpulse import cli
from voltpulse.config import Config
from voltpulse.daemon import Daemon
from voltpulse.overlay import Overlay
from voltpulse.power import PowerState
from voltpulse.render_stats import FrameStats, GLXTiming, SoftwareResolution, is_software_renderer
from voltpulse.x11_gl import PresentationClock, VBlank, X11Presenter, visual_rank


class VisualTests(unittest.TestCase):
    def test_composited_visual_requires_xrender_alpha(self):
        self.assertEqual(visual_rank(32, 255, True, True), 0)
        self.assertEqual(visual_rank(32, 255, False, True), 1)
        self.assertIsNone(visual_rank(32, 0, True, True))
        self.assertIsNone(visual_rank(24, 0, True, True))

    def test_uncomposited_visual_is_rgb_and_uses_opaque_backdrop(self):
        self.assertEqual(visual_rank(24, 0, True, False), 0)
        self.assertIsNone(visual_rank(32, 255, True, False))
        self.assertIsNone(visual_rank(24, 255, True, False))
        overlay = Overlay.__new__(Overlay)
        overlay.config, overlay.theme = replace(Config(), opacity=0.75), "emerald_liquid"
        result = overlay._style_for(Mock(voltpulse_opaque=True))
        self.assertEqual(result.opacity, 1.0)
        self.assertEqual(result.theme, "emerald_liquid")
        self.assertEqual(overlay._style_for(Mock(voltpulse_opaque=False)).opacity, 0.75)

    def test_native_failure_switches_to_gtk_on_idle(self):
        overlay = Overlay.__new__(Overlay)
        overlay._attach_renderer = Mock()
        native = Mock()
        window = Mock(voltpulse_native=native, voltpulse_native_signals=(1, 2, 3),
                      voltpulse_gl_area=None)
        with patch("voltpulse.overlay.GLib.idle_add") as idle:
            overlay._fall_back_native(window, native, RuntimeError("no matching drawable"))
            self.assertIsNone(window.voltpulse_native)
            self.assertFalse(idle.call_args.args[0]())
        native.close.assert_called_once_with()
        window.set_double_buffered.assert_called_once_with(True)
        overlay._attach_renderer.assert_called_once_with(window)

    def test_scene_publication_keeps_only_current_state_and_supports_unmap(self):
        native = X11Presenter.__new__(X11Presenter)
        native.condition = Condition()
        native.scene = None
        native.publish(1)
        native.publish(2)
        self.assertEqual(native.scene, 2)
        native.publish(None)
        self.assertIsNone(native.scene)


class PacingTests(unittest.TestCase):
    def test_msc_follows_fractional_refresh_and_caps_fast_displays(self):
        for refresh, expected in ((59940, 60), (120000, 120), (143981, 143)):
            with self.subTest(refresh=refresh):
                clock = PresentationClock(refresh)
                msc = 1000
                for _ in range(60):
                    msc = clock.advance_msc(msc)
                self.assertEqual(msc, 1000 + expected)
        self.assertAlmostEqual(PresentationClock(59940).period, 1 / 59.94)

    def test_timer_does_not_catch_up_after_a_stall(self):
        clock = PresentationClock(59940)
        self.assertEqual(clock.remaining(10), 0)
        clock.advance_timer(10)
        self.assertAlmostEqual(clock.remaining(10), 1 / 59.94)
        late = 11
        self.assertEqual(clock.remaining(late), 0)
        clock.advance_timer(late)
        self.assertGreater(clock.remaining(late), 0.016)

    def test_vblank_reanchors_after_a_missed_refresh(self):
        glx = Mock(xdisplay=9)
        targets = []

        def counters(_display, _drawable, ust, msc, _sbc):
            ct.cast(ust, ct.POINTER(ct.c_int64))[0] = 1000
            ct.cast(msc, ct.POINTER(ct.c_int64))[0] = 100
            return 1

        def rate(_display, _drawable, numerator, denominator):
            ct.cast(numerator, ct.POINTER(ct.c_int))[0] = 60000
            ct.cast(denominator, ct.POINTER(ct.c_int))[0] = 1001
            return 1

        def wait(_display, _drawable, target, divisor, remainder, _ust, msc, _sbc):
            targets.append(target)
            ct.cast(msc, ct.POINTER(ct.c_int64))[0] = target + (2 if len(targets) == 1 else 0)
            return 1

        glx.function.side_effect = lambda name, *_: {
            "glXGetSyncValuesOML": counters, "glXGetMscRateOML": rate, "glXWaitForMscOML": wait,
        }[name]
        clock = VBlank(glx, 20, 60000)
        clock.next()
        clock.next()
        self.assertEqual(targets, [101, 104])

    def test_gpu_fence_poll_does_not_block_or_flush(self):
        from collections import deque

        native = X11Presenter.__new__(X11Presenter)
        native.presenter = Mock()
        native.fences = deque([100, 101])
        gl = native.presenter.gl
        gl.ClientWaitSync.side_effect = [0x911B, 0x911A]
        self.assertFalse(native._gpu_ready(2))
        self.assertEqual(list(native.fences), [100, 101])
        self.assertTrue(native._gpu_ready(2))
        self.assertEqual(list(native.fences), [101])
        gl.ClientWaitSync.assert_called_with(100, 0, 0)
        gl.DeleteSync.assert_called_once_with(100)


class AdaptiveTests(unittest.TestCase):
    def test_renderer_names(self):
        for renderer in ("llvmpipe (LLVM 23.1.7)", "SOFTPIPE", "swrast", "Software Rasterizer"):
            with self.subTest(renderer=renderer):
                self.assertTrue(is_software_renderer(renderer, "Mesa"))
        self.assertTrue(is_software_renderer("", "SwiftShader"))
        self.assertFalse(is_software_renderer("Mesa Intel(R) Graphics", "Intel"))
        self.assertFalse(is_software_renderer(None, None))

    def test_sustained_slow_frames_reduce_and_fast_frames_recover(self):
        adaptive = SoftwareResolution()
        budget = 1 / 60
        self.assertEqual(adaptive.limit(2160), 1080)
        for _ in range(7):
            adaptive.record(0.025, 0.028, budget)
        self.assertEqual(adaptive.limit(2160), 1080)
        adaptive.record(0.025, 0.028, budget)
        self.assertEqual(adaptive.limit(2160), 720)
        for _ in range(25):
            adaptive.record(0.003, 0.033, budget)
        self.assertEqual(adaptive.limit(2160), 360)
        for _ in range(300):
            adaptive.record(0.002, budget, budget)
        self.assertEqual(adaptive.limit(2160), 1080)
        self.assertEqual(adaptive.limit(600), 600)

    def test_frame_window_counts_only_presented_frames(self):
        stats = FrameStats(1, 30000)
        self.assertAlmostEqual(stats.budget, 1 / 30)
        stats.set_backend("x11-glx")
        for index in range(21):
            end = 1 + index * 0.05
            stats.record(end - 0.009, end, (1280, 720), "llvmpipe", "Mesa")
        last = stats.snapshot(2)
        self.assertEqual(last["monitor"], 1)
        self.assertEqual(last["backend"], "x11-glx")
        self.assertEqual(last["fps"], 20)
        self.assertEqual(last["mean_frame_ms"], 9)
        self.assertEqual(last["gl_renderer"], "llvmpipe")
        self.assertEqual(last["gl_vendor"], "Mesa")
        self.assertEqual(last["frames"], 21)
        self.assertEqual(stats.snapshot(3.01)["fps"], 0)
        stats.set_backend("cairo")
        self.assertIsNone(stats.snapshot(3.01)["gl_renderer"])

    def test_glx_timings_separate_deliberate_pacing_from_submission(self):
        stats = FrameStats(0, 60000)
        stats.set_backend("x11-glx")
        stats.record(1.001, 1.008, (1920, 1080), "GPU", "Mesa", glx=GLXTiming(
            "vblank", 1, .011, .001, .002, .004, 2,
        ))
        result = stats.snapshot(1.05, ("swap", 1.009))
        self.assertEqual(result["mean_frame_ms"], 7)
        self.assertEqual(result["glx"], {
            "clock": "vblank", "swap_interval": 1,
            "mean_pace_ms": 11, "max_pace_ms": 11,
            "mean_fence_ms": 1, "max_fence_ms": 1,
            "mean_draw_ms": 2, "max_draw_ms": 2,
            "mean_swap_ms": 4, "max_swap_ms": 4,
            "fence_skips": 2, "busy_phase": "swap", "busy_ms": 41,
        })

    def test_fps_counts_wall_time_after_a_burst(self):
        stats = FrameStats(0, 60000)
        stats.set_backend("x11-glx")
        stats.record(0, 0, None)
        for index in range(1, 31):
            end = .5 + index / 60
            stats.record(end, end, None)
        self.assertEqual(stats.snapshot(1)["fps"], 30)
        self.assertEqual(stats.snapshot(1.5)["fps"], 30)


class DiagnosticTests(unittest.TestCase):
    def test_daemon_reports_active_and_finished_playback(self):
        daemon = Daemon.__new__(Daemon)
        daemon.monitor = Mock(state=PowerState(True, 96, 65, True))
        daemon.config = Config()
        daemon.finished_playback = None
        daemon.playback_id = 12
        renders = [{"backend": "x11-glx", "fps": 60}]
        overlay = Mock()
        overlay.stats.return_value = renders
        daemon.overlay = overlay
        self.assertEqual(daemon.handle({"command": "status"})["render"], renders)
        message = {"command": "render-stats", "playback": 12}
        self.assertEqual(daemon.handle(message), {"active": True, "render": renders})
        daemon._overlay_closed(overlay)
        self.assertNotIn("render", daemon.handle({"command": "status"}))
        self.assertEqual(daemon.handle(message), {"active": False, "render": renders})
        self.assertEqual(daemon.handle({**message, "playback": 31}), {"active": False, "render": []})

    def test_preview_and_test_plug_poll_the_requested_playback(self):
        stats = FrameStats(0, 60000)
        stats.set_backend("x11-glx")
        stats.record(1, 1.01, (3840, 2160), "GPU", "Vendor")
        for command in ("preview", "test-plug"):
            with self.subTest(command=command), patch("voltpulse.cli._ensure_daemon"):
                with patch("voltpulse.cli.ipc.request", side_effect=[
                    {"playback": 12}, {"active": False, "render": [stats.snapshot(1.01)]},
                ]) as ipc, redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(cli.main([command, "--stats"]), 0)
                    self.assertEqual(ipc.call_args_list[0].args, (command,))
                    self.assertEqual(ipc.call_args_list[0].kwargs, {"theme": None, "stats": True})
                    self.assertEqual(ipc.call_args_list[1].args, ("render-stats",))
                    self.assertEqual(ipc.call_args_list[1].kwargs, {"playback": 12})
                    self.assertIn("x11-glx  GPU", output.getvalue())
                    self.assertIn("3840×2160", output.getvalue())
