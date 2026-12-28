from dataclasses import replace
import unittest

import cairo

from voltpulse.config import Config
from voltpulse.power import PowerState
from voltpulse.themes import EffectsPlane, RENDERERS, render
from voltpulse.themes.common import status_badge


class RenderingTests(unittest.TestCase):
    def test_themes_render_bilingual_text_on_varied_geometry(self):
        power = PowerState(True, 96, 65, True)
        frame_hashes = set()
        for name in RENDERERS:
            with self.subTest(theme=name):
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 360)
                context = cairo.Context(surface)
                config = replace(Config(), theme=name)
                render(context, 640, 360, 1.8, power, config)
                original = bytes(surface.get_data())
                self.assertNotEqual(original, bytes(len(original)))
                frame_hashes.add(hash(original))
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 380, 640)
                config = replace(config, text_zh="自定义中英文案", text_en="Charged! " * 100,
                                 size_zh=52, size_en=38)
                render(cairo.Context(surface), 380, 640, 0.35, power, config, exit_progress=0.2)
        self.assertEqual(len(frame_hashes), len(RENDERERS))

    def test_caption_toggles_change_the_render(self):
        power = PowerState()
        renders = []
        for config in (Config(), replace(Config(), show_zh=False), replace(Config(), show_en=False)):
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 240)
            render(cairo.Context(surface), 400, 240, 1.8, power, config)
            renders.append(hash(bytes(surface.get_data())))
        self.assertEqual(len(set(renders)), 3)

    def test_badge_levels_and_no_zero_watts(self):
        for watts, english in (
            (65, "HYPER CHARGE · 65W"), (18, "FAST CHARGE · 18W"),
            (8, "CHARGING · 8W"), (None, "CHARGING"),
        ):
            with self.subTest(watts=watts):
                self.assertEqual(status_badge(PowerState(True, 96, watts, True))[1], english)
        self.assertEqual(status_badge(PowerState(True, 96, 15))[1], "AC POWER CONNECTED")

    def test_live_cairo_raster_uses_device_pixels_and_quality_cap(self):
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1080, 2200)
        surface.set_device_scale(2, 2)
        context = cairo.Context(surface)
        plane = EffectsPlane()
        for quality, raster_height in (("balanced", 720), ("high", 1080), ("4k", 2160)):
            with self.subTest(quality=quality):
                render(context, 540, 1100, 1.8, PowerState(True, 96, 65, True),
                       replace(Config(), quality=quality), effects_plane=plane)
                self.assertEqual(plane.surface.get_height(), raster_height)
                cached = plane.foreground["readout"][1]
                self.assertEqual(cached.get_device_scale(), (2, 2))
