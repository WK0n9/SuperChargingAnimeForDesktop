"""Present desktop OpenGL directly into a GTK-managed X11 window."""

from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
import ctypes as c
from functools import lru_cache
import logging
from threading import Condition, Thread
import time

P = c.c_void_p
I = c.c_int
U = c.c_uint
XID = c.c_ulong

GLX_FBCONFIG_ID = 0x8013
GLX_VISUAL_ID = 0x800B
GLX_ALPHA_SIZE = 11
GLX_SAMPLE_BUFFERS = 100000

_capsule_pointer = c.pythonapi.PyCapsule_GetPointer
_capsule_pointer.argtypes = (c.py_object, c.c_char_p)
_capsule_pointer.restype = P


def _bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


def visual_rank(depth, alpha, preferred, composited):
    """Prefer GDK's own visual within the requested X11 channel layout."""
    if composited and depth == 32 and alpha:
        return 0 if preferred else 1
    if not composited and depth == 24 and not alpha:
        return 0 if preferred else 1
    return None


@lru_cache(maxsize=1)
def init_xlib():
    """Initialize Xlib before Gtk.init_check can open an X11 connection."""
    library = c.CDLL("libX11.so.6")
    if not _bind(library, "XInitThreads", I)():
        raise RuntimeError("Xlib threading is unavailable")
    return library


class DirectFormat(c.Structure):
    _fields_ = [(name, c.c_short) for name in (
        "red", "redMask", "green", "greenMask", "blue", "blueMask", "alpha", "alphaMask",
    )]


class PictFormat(c.Structure):
    _fields_ = [("id", XID), ("type", I), ("depth", I), ("direct", DirectFormat)]


class GLX:
    def __init__(self, screen):
        lib = c.CDLL("libGLX.so.0")
        x11 = init_xlib()
        self.xfree = _bind(x11, "XFree", I, P)
        self.display = screen.get_display()
        self.xdisplay = _xdisplay(self.display)
        self.screen = screen.get_screen_number()
        self.choose = _bind(lib, "glXChooseFBConfig", c.POINTER(P), P, I, c.POINTER(I), c.POINTER(I))
        self.attribute = _bind(lib, "glXGetFBConfigAttrib", I, P, P, I, c.POINTER(I))
        self.create_window = _bind(lib, "glXCreateWindow", XID, P, P, XID, c.POINTER(I))
        self.destroy_window = _bind(lib, "glXDestroyWindow", None, P, XID)
        self.destroy_context = _bind(lib, "glXDestroyContext", None, P, P)
        self.direct = _bind(lib, "glXIsDirect", I, P, P)
        self.make_current = _bind(lib, "glXMakeContextCurrent", I, P, XID, XID, P)
        self.swap = _bind(lib, "glXSwapBuffers", None, P, XID)
        self.proc = _bind(lib, "glXGetProcAddressARB", P, c.c_char_p)
        extensions = _bind(lib, "glXQueryExtensionsString", c.c_char_p, P, I)
        query = _bind(lib, "glXQueryVersion", I, P, c.POINTER(I), c.POINTER(I))
        major, minor = I(), I()
        if not query(self.xdisplay, c.byref(major), c.byref(minor)) or (major.value, minor.value) < (1, 3):
            raise RuntimeError("GLX 1.3 is unavailable")
        self.extensions = (extensions(self.xdisplay, self.screen) or b"").split()
        if b"GLX_ARB_create_context_profile" not in self.extensions:
            raise RuntimeError("GLX core profiles are unavailable")
        self.create_context = self.function(
            "glXCreateContextAttribsARB", P, P, P, P, I, c.POINTER(I),
        )

    def function(self, name, result, *arguments):
        address = self.proc(name.encode("ascii"))
        if not address:
            raise RuntimeError(f"{name} is unavailable")
        return c.CFUNCTYPE(result, *arguments)(address)

    @contextmanager
    def checked(self):
        self.display.error_trap_push()
        try:
            yield
        finally:
            error = self.display.error_trap_pop()
        if error:
            raise RuntimeError(f"X11 rejected GLX setup (X error {error})")

    def _attribute(self, config, name, default=0):
        value = I()
        if self.attribute(self.xdisplay, config, name, c.byref(value)):
            return default
        return value.value

    def select(self, screen):
        gdk = c.CDLL("libgdk-3.so.0")
        render = c.CDLL("libXrender.so.1")
        find_format = _bind(render, "XRenderFindVisualFormat", c.POINTER(PictFormat), P, P)
        get_xvisual = _bind(gdk, "gdk_x11_visual_get_xvisual", P, P)
        composited = screen.is_composited()
        preferred = screen.get_rgba_visual() if composited else screen.get_system_visual()
        attributes = (I * 17)(
            0x8010, 1,  # GLX_DRAWABLE_TYPE, GLX_WINDOW_BIT
            0x8011, 1,  # GLX_RENDER_TYPE, GLX_RGBA_BIT
            0x8012, 1,  # GLX_X_RENDERABLE
            5, 1,       # GLX_DOUBLEBUFFER
            8, 8, 9, 8, 10, 8, GLX_ALPHA_SIZE, 8 if composited else 0,
            0,
        )
        count = I()
        configs = self.choose(self.xdisplay, self.screen, attributes, c.byref(count))
        best = None
        try:
            visual_ranks = {}
            for index in range(count.value):
                config = configs[index]
                visual_id = self._attribute(config, GLX_VISUAL_ID)
                if not visual_id:
                    continue
                if visual_id not in visual_ranks:
                    visual = screen.lookup_visual(visual_id)
                    rank = None
                    if visual is not None:
                        xvisual = get_xvisual(_capsule_pointer(visual.__gpointer__, None))
                        # Use the XRender format to distinguish true ARGB from padding.
                        picture = find_format(self.xdisplay, xvisual)
                        if picture and picture.contents.type == 1:
                            alpha = picture.contents.direct.alphaMask
                            rank = visual_rank(visual.get_depth(), alpha, visual == preferred, composited)
                    visual_ranks[visual_id] = visual, rank
                visual, rank = visual_ranks[visual_id]
                if rank is not None:
                    # Avoid allocating multisample buffers for an antialiased GLSL quad.
                    key = rank, self._attribute(config, GLX_SAMPLE_BUFFERS)
                    if best is None or key < best[0]:
                        best = key, config, visual
        finally:
            if configs:
                self.xfree(configs)
        if best is None:
            layout = "32-bit ARGB" if composited else "24-bit RGB"
            raise RuntimeError(f"No double-buffered {layout} GLX window visual")
        return self._attribute(best[1], GLX_FBCONFIG_ID), best[2]

    def config_by_id(self, config_id):
        attributes = (I * 3)(GLX_FBCONFIG_ID, config_id, 0)
        count = I()
        configs = self.choose(self.xdisplay, self.screen, attributes, c.byref(count))
        try:
            if not configs or not count.value:
                raise RuntimeError("Selected GLX FBConfig is unavailable on the render connection")
            return configs[0]
        finally:
            if configs:
                self.xfree(configs)

    def set_swap_interval(self, drawable, interval):
        if b"GLX_EXT_swap_control" in self.extensions:
            set_interval = self.function("glXSwapIntervalEXT", None, P, XID, I)
            set_interval(self.xdisplay, drawable, interval)
            query = _bind(c.CDLL("libGLX.so.0"), "glXQueryDrawable", None, P, XID, I, c.POINTER(U))
            actual = U()
            query(self.xdisplay, drawable, 0x20F1, c.byref(actual))  # GLX_SWAP_INTERVAL_EXT
            return actual.value
        if b"GLX_MESA_swap_control" in self.extensions:
            set_interval = self.function("glXSwapIntervalMESA", I, U)
            get_interval = self.function("glXGetSwapIntervalMESA", I)
            if set_interval(interval) == 0:
                return get_interval()
        if interval > 0 and b"GLX_SGI_swap_control" in self.extensions:
            set_interval = self.function("glXSwapIntervalSGI", I, I)
            if set_interval(interval) == 0:
                return interval
        return None


def _xdisplay(display):
    gdk = c.CDLL("libgdk-3.so.0")
    get_display = _bind(gdk, "gdk_x11_display_get_xdisplay", P, P)
    return get_display(_capsule_pointer(display.__gpointer__, None))


def _keep_composited(display, xid):
    x11 = init_xlib()
    xdisplay = _xdisplay(display)
    atom = _bind(x11, "XInternAtom", XID, P, c.c_char_p, I)
    change = _bind(x11, "XChangeProperty", I, P, XID, XID, XID, I, I, P, I)
    value = c.c_ulong(2)
    # Xlib expects a C long for format 32, even when long itself is 64-bit.
    change(xdisplay, xid, atom(xdisplay, b"_NET_WM_BYPASS_COMPOSITOR", 0),
           6, 32, 0, c.byref(value), 1)  # XA_CARDINAL, PropModeReplace


class PresentationClock:
    """Advance X11 MSC at the output rate, capped at an average of 60 FPS."""

    def __init__(self, refresh_millihz):
        self.refresh = refresh_millihz or 60000
        self.rate = min(60000, self.refresh)
        self.period = 1000 / self.rate
        self.phase = 0
        self.deadline = None

    def advance_msc(self, last_msc):
        stride, self.phase = divmod(self.phase + self.refresh, self.rate)
        return last_msc + stride

    def remaining(self, now):
        return 0.0 if self.deadline is None else max(0.0, self.deadline - now)

    def advance_timer(self, now):
        scheduled = now if self.deadline is None else self.deadline
        # Absorb a small scheduler delay without allowing catch-up bursts.
        self.deadline = max(scheduled + self.period, now + self.period - 0.0005)


class VBlank:
    """Wait for the next selected refresh on the private GLX connection."""

    def __init__(self, glx, drawable, refresh_millihz):
        value = c.c_int64
        counters = (c.POINTER(value),) * 3
        get_values = glx.function("glXGetSyncValuesOML", I, P, XID, *counters)
        self.wait = glx.function("glXWaitForMscOML", I, P, XID, value, value, value, *counters)
        get_rate = glx.function("glXGetMscRateOML", I, P, XID, c.POINTER(I), c.POINTER(I))
        self.arguments = glx.xdisplay, drawable
        self.ust, self.msc, self.sbc = value(), value(), value()
        self.counters = tuple(c.byref(counter) for counter in (self.ust, self.msc, self.sbc))
        if not get_values(*self.arguments, *self.counters) or self.ust.value <= 0:
            raise RuntimeError("GLX did not supply a vblank clock")
        numerator, denominator = I(), I()
        if get_rate(*self.arguments, c.byref(numerator), c.byref(denominator)):
            if numerator.value > 0 and denominator.value > 0:
                refresh_millihz = round(1000 * numerator.value / denominator.value)
        self.schedule = PresentationClock(refresh_millihz)

    def next(self):
        target = self.schedule.advance_msc(self.msc.value)
        if not self.wait(*self.arguments, target, 0, 0, *self.counters) or self.msc.value < target:
            raise RuntimeError("GLX could not wait for the next video refresh")


@dataclass(frozen=True)
class FrameScene:
    width: int
    height: int
    scale: int
    state: object
    config: object
    started_at: float
    fade_at: float | None


class X11Presenter:
    backend = "x11-glx"

    def __init__(self, screen, refresh_millihz):
        from .presenter import Presenter

        self.config_id, self.visual = GLX(screen).select(screen)
        if not self.config_id:
            raise RuntimeError("Selected GLX visual has no FBConfig ID")
        self.presenter = Presenter()
        self.render_display = self.glx = self.context = None
        self.drawable = 0
        self.fences = deque()
        self.refresh_millihz = refresh_millihz
        self.swap_interval = None
        self.condition = Condition()
        self.scene = None
        self.stopping = False
        self.worker = None
        # A stalled GTK loop should never cause an unbounded diagnostics queue.
        self.results = deque(maxlen=256)
        self.phase = None

    def realize(self, window):
        from gi.repository import Gdk, GdkX11

        self.stopping = False
        self.results.clear()
        native = window.get_window()
        if not native.ensure_native():
            raise RuntimeError("Could not create an X11 window for GLX")
        native.set_background_pattern(None)
        gtk_display = window.get_display()
        xid = native.get_xid()
        if window.get_screen().is_composited():
            _keep_composited(gtk_display, xid)
        # Publish the XID and its hints before a second client references it.
        gtk_display.sync()
        render_display = Gdk.Display.open(gtk_display.get_name())
        if render_display is None or render_display == gtk_display:
            raise RuntimeError("Could not open an independent X11 render connection")
        self.render_display = render_display
        if not isinstance(render_display, GdkX11.X11Display):
            raise RuntimeError("The render connection is not an X11 display")

        glx = self.glx = GLX(self.render_display.get_default_screen())
        config = glx.config_by_id(self.config_id)
        attributes = (I * 7)(0x2091, 3, 0x2092, 3, 0x9126, 1, 0)
        with glx.checked():
            self.context = glx.create_context(glx.xdisplay, config, None, True, attributes)
            if not self.context or not glx.direct(glx.xdisplay, self.context):
                raise RuntimeError("Could not create a direct OpenGL 3.3 context")
            self.drawable = glx.create_window(glx.xdisplay, config, xid, None)
            if not self.drawable:
                raise RuntimeError("Could not create a GLX window")
        with glx.checked(), self.current(gtk_thread=True):
            self.presenter.identify_renderer()
        try:
            with glx.checked(), self.current(gtk_thread=True):
                interval = 0 if self.presenter.software is not None else 1
                self.swap_interval = glx.set_swap_interval(self.drawable, interval)
        except RuntimeError as error:
            self.swap_interval = None
            logging.debug("GLX swap control unavailable: %s", error)
        worker = Thread(target=self._render_loop, name="VoltPulse GLX", daemon=True)
        worker.start()
        self.worker = worker

    @contextmanager
    def current(self, *, gtk_thread=False):
        glx = self.glx
        previous = None
        if gtk_thread:
            from gi.repository import Gdk
            previous = Gdk.GLContext.get_current()
            if previous is not None:
                Gdk.GLContext.clear_current()
        try:
            if not glx.make_current(glx.xdisplay, self.drawable, self.drawable, self.context):
                raise RuntimeError("Could not bind the GLX window context")
            yield
        finally:
            glx.make_current(glx.xdisplay, 0, 0, None)
            if previous is not None:
                previous.make_current()

    def publish(self, scene):
        with self.condition:
            if self.scene != scene:
                self.scene = scene
                self.condition.notify()

    def completed(self):
        while True:
            try:
                result = self.results.popleft()
            except IndexError:
                return
            if isinstance(result, Exception):
                raise result
            yield result

    def _vblank(self):
        if self.presenter.software is None and b"GLX_OML_sync_control" in self.glx.extensions:
            try:
                return VBlank(self.glx, self.drawable, self.refresh_millihz)
            except RuntimeError as error:
                logging.debug("GLX vblank clock unavailable: %s", error)
        return None

    def _gpu_ready(self, max_in_flight):
        gl = self.presenter.gl
        if len(self.fences) < max_in_flight:
            return True
        # A swap has already flushed this fence. Wait time is budgeted by
        # the presentation clock, so a busy GPU loses this slot immediately.
        result = gl.ClientWaitSync(self.fences[0], 0, 0)
        if result == 0x911B:  # GL_TIMEOUT_EXPIRED
            return False
        if result == 0x911D:  # GL_WAIT_FAILED
            raise RuntimeError("GLX frame synchronization failed")
        gl.DeleteSync(self.fences.popleft())
        return True

    def _render_loop(self):
        try:
            with self.current():
                try:
                    self.presenter.prepare()
                    self._present_frames()
                finally:
                    while self.fences:
                        self.presenter.gl.DeleteSync(self.fences.popleft())
                    self.presenter.release()
        except (OSError, RuntimeError, ValueError) as error:
            self.results.append(error)
        finally:
            self.phase = None

    def _present_frames(self):
        from .render_stats import GLXTiming
        from .themes import animation_progress

        clock = PresentationClock(self.refresh_millihz)
        software = self.presenter.software
        max_in_flight = 1 if software is not None else 2
        vblank = None
        probe_vblank = True
        last_frame = None
        fence_skips = 0
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.stopping or self.scene is not None)
                if self.stopping:
                    return
            if probe_vblank and last_frame is not None:
                # The first swap gives a newly mapped X11 window a Present clock.
                vblank = self._vblank()
                probe_vblank = False
            pace_start = time.monotonic()
            self.phase = ("vblank" if vblank is not None else "timer", pace_start)
            if vblank is not None:
                try:
                    vblank.next()
                except RuntimeError as error:
                    logging.debug("Switching GLX to the monotonic frame clock: %s", error)
                    vblank = None
            with self.condition:
                while not self.stopping and self.scene is not None and vblank is None:
                    remaining = clock.remaining(time.monotonic())
                    if not remaining:
                        break
                    self.condition.wait(remaining)
                if self.stopping:
                    return
                scene = self.scene
            if scene is None:
                continue
            started = time.monotonic()
            clock.advance_timer(started)
            elapsed, _, exit_progress = animation_progress(
                started, scene.started_at, scene.fade_at, scene.config.duration,
            )
            if exit_progress >= 1:
                self.phase = None
                with self.condition:
                    self.condition.wait_for(lambda: self.stopping or self.scene is not scene)
                continue

            self.phase = ("fence", started)
            if not self._gpu_ready(max_in_flight):
                fence_skips += 1
                continue
            draw_start = time.monotonic()
            self.phase = ("draw", draw_start)
            self.presenter.draw(scene.width, scene.height, scene.scale, elapsed,
                                scene.state, scene.config, exit_progress)
            fence = self.presenter.gl.FenceSync(0x9117, 0)  # GL_SYNC_GPU_COMMANDS_COMPLETE
            if not fence:
                raise RuntimeError("Could not synchronize GLX frames")
            self.fences.append(fence)
            swap_start = time.monotonic()
            self.phase = ("swap", swap_start)
            self.glx.swap(self.glx.xdisplay, self.drawable)
            finished = time.monotonic()
            self.phase = None

            if software is not None:
                interval = finished - last_frame if last_frame is not None else None
                software.record(finished - started, interval, clock.period)
            last_frame = finished
            timing = GLXTiming(
                "vblank" if vblank is not None else "timer", self.swap_interval,
                started - pace_start, draw_start - started, swap_start - draw_start,
                finished - swap_start, fence_skips,
            )
            fence_skips = 0
            self.results.append((started, finished, self.presenter.energy_size,
                                 self.presenter.renderer, self.presenter.vendor, None, timing))

    def close(self):
        if self.worker is not None:
            with self.condition:
                self.stopping = True
                self.scene = None
                self.condition.notify()
            self.worker.join()
            self.worker = None
        try:
            if self.glx is not None:
                with self.glx.checked():
                    if self.drawable:
                        self.glx.destroy_window(self.glx.xdisplay, self.drawable)
                    if self.context:
                        self.glx.destroy_context(self.glx.xdisplay, self.context)
        except RuntimeError as error:
            logging.debug("GLX drawable already unavailable during cleanup: %s", error)
        finally:
            self.drawable, self.context, self.glx = 0, None, None
            if self.render_display is not None:
                self.render_display.close()
                self.render_display = None
