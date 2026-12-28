"""Exercise the real GL presenter on a headless EGL pbuffer when Mesa is available."""

import ctypes as ct
from dataclasses import replace
import unittest
from unittest.mock import patch

from voltpulse import THEMES
from voltpulse.config import Config
from voltpulse.power import PowerState
from voltpulse.presenter import Presenter, render_size

P, I, U = ct.c_void_p, ct.c_int, ct.c_uint


class EGLUnavailable(RuntimeError):
    pass


class SurfacelessContext:
    def __init__(self, width, height):
        self.display = self.surface = self.context = None
        try:
            self.egl = ct.CDLL("libEGL.so.1")
            self.epoxy = ct.CDLL("libepoxy.so.0")
            self._initialize(width, height)
        except (OSError, AttributeError) as error:
            self.close()
            raise EGLUnavailable(str(error)) from error
        except EGLUnavailable:
            self.close()
            raise

    def _bind(self, name, result, *args):
        function = getattr(self.egl, name)
        function.restype = result
        function.argtypes = args
        return function

    def _initialize(self, width, height):
        def params(*args):
            return (I * len(args))(*args)

        def require(value, description):
            if not value:
                raise EGLUnavailable(f"Could not {description} in a surfaceless EGL context")
            return value

        display = self._bind("eglGetPlatformDisplay", P, U, P, P)(0x31DD, None, None)
        initialize = self._bind("eglInitialize", U, P, P, P)
        require(display and initialize(display, None, None), "initialize EGL")
        self.display = display
        require(self._bind("eglBindAPI", U, U)(0x30A2), "bind the desktop GL API")
        config = P()
        count = I()
        choose = self._bind("eglChooseConfig", U, P, P, P, I, P)
        attributes = params(0x3033, 1, 0x3040, 8, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8, 0x3038)
        require(choose(display, attributes, ct.byref(config), 1, ct.byref(count)) and count.value,
                "choose a desktop GL pbuffer config")
        create_surface = self._bind("eglCreatePbufferSurface", P, P, P, P)
        self.surface = require(create_surface(display, config, params(0x3057, width, 0x3056, height, 0x3038)),
                               "create a pbuffer")
        create_context = self._bind("eglCreateContext", P, P, P, P, P)
        self.context = require(create_context(display, config, None, params(0x3098, 3, 0x30FB, 3, 0x3038)),
                               "create an OpenGL 3.3 context")
        make_current = self._bind("eglMakeCurrent", U, P, P, P, P)
        require(make_current(display, self.surface, self.surface, self.context), "make the context current")
        self.read_pixels = ct.CFUNCTYPE(None, I, I, I, I, U, U, P).in_dll(self.epoxy, "epoxy_glReadPixels")
        self.gl_error = ct.CFUNCTYPE(U).in_dll(self.epoxy, "epoxy_glGetError")

    def sample(self, x, y):
        pixel = (ct.c_ubyte * 4)()
        self.read_pixels(x, y, 1, 1, 0x1908, 0x1401, ct.byref(pixel))
        return tuple(pixel)

    def close(self):
        if self.display is None:
            return
        self._bind("eglMakeCurrent", U, P, P, P, P)(self.display, None, None, None)
        if self.context:
            self._bind("eglDestroyContext", U, P, P)(self.display, self.context)
        if self.surface:
            self._bind("eglDestroySurface", U, P, P)(self.display, self.surface)
        self._bind("eglTerminate", U, P)(self.display)
        self.display = None


class ShaderTests(unittest.TestCase):
    def test_quality_resolves_physical_pixels_without_native_cap(self):
        self.assertEqual(render_size(1920, 1080, 2, "4k"), (3840, 2160))
        self.assertEqual(render_size(2560, 1440, 2, "4k"), (5120, 2880))
        self.assertEqual(render_size(1920, 1080, 2, "high"), (1920, 1080))
        self.assertEqual(render_size(1920, 1080, 2, "balanced"), (1280, 720))
        self.assertEqual(render_size(800, 450, 1, "balanced"), (800, 450))
        with self.assertRaises(ValueError):
            render_size(800, 0, 1, "4k")

    def test_programs_render_all_themes_and_scaled_framebuffer_path(self):
        try:
            context = SurfacelessContext(960, 800)
        except EGLUnavailable as error:
            self.skipTest(str(error))
        self.addCleanup(context.close)
        presenter = Presenter(adaptive=False)
        self.addCleanup(presenter.release)
        state = PowerState(True, 96, 65, True)
        native = []
        for theme in THEMES:
            with self.subTest(theme=theme):
                config = replace(Config(), theme=theme)
                presenter.draw(960, 800, 1, 1.8, state, config, 0)
                native.append(context.sample(480, 510))
                self.assertIn(context.sample(12, 12)[3], range(222, 229))
                self.assertEqual(context.gl_error(), 0)
        self.assertEqual(len(set(native)), len(THEMES))
        presenter.draw(960, 800, 1, 1.8, state, replace(Config(), quality="balanced"), 0)
        self.assertEqual(presenter.target_size, (864, 720))
        self.assertIn(context.sample(12, 12)[3], range(222, 229))
        self.assertEqual(context.gl_error(), 0)
        presenter.draw(960, 800, 1, 5, state, Config(), 1.0)
        self.assertEqual(context.sample(12, 12), (0, 0, 0, 0))

    def test_software_reduces_only_the_energy_target(self):
        try:
            context = SurfacelessContext(2048, 1152)
        except EGLUnavailable as error:
            self.skipTest(str(error))
        self.addCleanup(context.close)
        presenter = Presenter()
        self.addCleanup(presenter.release)
        with patch("voltpulse.presenter.is_software_renderer", return_value=True):
            presenter.draw(1024, 576, 2, 1.8, PowerState(True, 96, 65, True), Config(), 0)
        self.assertEqual(presenter.target_size, (1920, 1080))
        label = presenter.labels.foreground["readout"][1]
        self.assertEqual(label.get_device_scale(), (2, 2))
        self.assertEqual(context.gl_error(), 0)
