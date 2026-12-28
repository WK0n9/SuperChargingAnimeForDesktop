"""Native OpenGL energy scene with PangoCairo foreground textures."""

import ctypes as c
import math
import sys

from . import THEMES
from .config import QUALITY_HEIGHTS
from .render_stats import SoftwareResolution, is_software_renderer
from .shaders import ENERGY_FRAGMENT, ENERGY_VERTEX, QUAD_VERTEX, TEXTURE_FRAGMENT
from .themes import EffectsPlane, ENTER_SECONDS, RENDERERS
from .themes.common import RADIUS, Scene, ease_out_back, smooth

# GTK 3 already depends on libepoxy to resolve entry points for its current GL context.
ENUM = c.c_uint
INT = c.c_int
ID = c.c_uint
FLOAT = c.c_float
POINTER = c.c_void_p
TEXT = c.c_char_p

TEXTURE = 0x0DE1
DRAW_FRAMEBUFFER = 0x8CA9
DRAW_FRAMEBUFFER_BINDING = 0x8CA6
COLOR_ATTACHMENT = 0x8CE0
FRAMEBUFFER_COMPLETE = 0x8CD5
BLEND = 0x0BE2
TRIANGLE_STRIP = 0x0005
RGBA = 0x1908
BGRA = 0x80E1
RGBA8 = 0x8058
UNSIGNED_BYTE = 0x1401
THEME_INDEX = {name: index for index, name in enumerate(THEMES)}

class GL:
    @staticmethod
    def library():
        if sys.byteorder != "little":
            raise RuntimeError("The GTK GL presenter requires little-endian Cairo surfaces")
        return c.CDLL("libepoxy.so.0")

    def __init__(self):
        lib = self.library()

        def bind(name, result, *types):
            function = c.CFUNCTYPE(result, *types).in_dll(lib, "epoxy_gl" + name)
            setattr(self, name, function)

        bind("CreateShader", ID, ENUM)
        bind("ShaderSource", None, ID, INT, c.POINTER(TEXT), POINTER)
        bind("CompileShader", None, ID)
        bind("GetShaderiv", None, ID, ENUM, c.POINTER(INT))
        bind("GetShaderInfoLog", None, ID, INT, POINTER, POINTER)
        bind("CreateProgram", ID)
        bind("AttachShader", None, ID, ID)
        bind("LinkProgram", None, ID)
        bind("GetProgramiv", None, ID, ENUM, c.POINTER(INT))
        bind("GetProgramInfoLog", None, ID, INT, POINTER, POINTER)
        bind("DeleteShader", None, ID)
        bind("DeleteProgram", None, ID)
        for operation in ("GenTextures", "GenVertexArrays", "GenFramebuffers",
                          "DeleteTextures", "DeleteVertexArrays", "DeleteFramebuffers"):
            bind(operation, None, INT, c.POINTER(ID))
        bind("BindVertexArray", None, ID)
        bind("UseProgram", None, ID)
        bind("GetUniformLocation", INT, ID, TEXT)
        bind("Uniform1i", None, INT, INT)
        bind("Uniform1f", None, INT, FLOAT)
        bind("Uniform2f", None, INT, FLOAT, FLOAT)
        bind("Uniform4fv", None, INT, INT, c.POINTER(FLOAT))
        bind("Uniform4f", None, INT, FLOAT, FLOAT, FLOAT, FLOAT)
        bind("ActiveTexture", None, ENUM)
        bind("BindTexture", None, ENUM, ID)
        bind("BindFramebuffer", None, ENUM, ID)
        bind("FramebufferTexture2D", None, ENUM, ENUM, ENUM, ID, INT)
        bind("CheckFramebufferStatus", ENUM, ENUM)
        bind("GetString", TEXT, ENUM)
        bind("FenceSync", POINTER, ENUM, ENUM)
        bind("ClientWaitSync", ENUM, POINTER, ENUM, c.c_uint64)
        bind("DeleteSync", None, POINTER)
        bind("GetIntegerv", None, ENUM, c.POINTER(INT))
        bind("Viewport", None, INT, INT, INT, INT)
        bind("TexParameteri", None, ENUM, ENUM, INT)
        bind("TexImage2D", None, ENUM, INT, INT, INT, INT, INT, ENUM, ENUM, POINTER)
        bind("TexSubImage2D", None, ENUM, INT, INT, INT, INT, INT, ENUM, ENUM, POINTER)
        bind("ClearColor", None, FLOAT, FLOAT, FLOAT, FLOAT)
        bind("Clear", None, ENUM)
        bind("Enable", None, ENUM)
        bind("Disable", None, ENUM)
        bind("BlendFunc", None, ENUM, ENUM)
        bind("DrawArrays", None, ENUM, INT, INT)


def render_size(width, height, device_scale, quality):
    """Size of the energy pass in physical pixels. Native quality has no height cap."""
    if min(width, height, device_scale) <= 0:
        raise ValueError("GL viewport dimensions and device scale must be positive")
    width, height = round(width * device_scale), round(height * device_scale)
    limit = QUALITY_HEIGHTS.get(quality)
    if limit is not None and height > limit:
        return max(1, round(width * limit / height)), limit
    return max(1, width), max(1, height)


def _drops(scene, emerald):
    """Compute seven animated SDF centers once per frame, outside the fragment loop."""
    values = []
    floor = scene.floor - 32
    for index in range(7):
        phase = (scene.time / 2.12 + index / 7) % 1.0
        drift = math.sin(index * 2.25) * (138 if emerald else 75)
        x = drift * (1 - phase * 0.82) + math.sin(phase * 5.5 + index) * 12
        y = floor - (floor - RADIUS + 4) * phase ** 1.41
        radius = (3.15 + (index * 3 % 5)) * (1.03 - 0.24 * phase)
        presence = smooth(phase * 12) * smooth((1 - phase) * 13)
        values.extend((x, y, radius, presence))
    return (FLOAT * len(values))(*values)


class Presenter:
    """Draw the energy scene in GLSL and composite cached premultiplied foreground textures."""

    def __init__(self, *, adaptive=True):
        self.gl = GL()
        self.adaptive = adaptive
        self.renderer = self.vendor = self.software = None
        self.energy_size = None
        self.energy_program = self.texture_program = 0
        self.vertex_array = ID()
        self.quality_target = ID()
        self.textures = (ID * 3)()
        self.labels = EffectsPlane()
        self.uploaded = [None, None]
        self.sizes = [(0, 0), (0, 0)]
        self.target_size = None

    @staticmethod
    def _check(identifier, status, getter, get_log):
        value = INT()
        getter(identifier, status, c.byref(value))
        if not value.value:
            diagnostic = c.create_string_buffer(4096)
            get_log(identifier, len(diagnostic), None, diagnostic)
            raise RuntimeError(diagnostic.value.decode(errors="replace") or "VoltPulse GL program failed")

    def _link(self, fragment, vertex=QUAD_VERTEX):
        gl = self.gl
        shaders = []
        program = gl.CreateProgram()
        try:
            for shader_type, source in ((0x8B31, vertex), (0x8B30, fragment)):
                shader = gl.CreateShader(shader_type)
                shaders.append(shader)
                text = TEXT(source)
                gl.ShaderSource(shader, 1, c.byref(text), None)
                gl.CompileShader(shader)
                self._check(shader, 0x8B81, gl.GetShaderiv, gl.GetShaderInfoLog)
                gl.AttachShader(program, shader)
            gl.LinkProgram(program)
            self._check(program, 0x8B82, gl.GetProgramiv, gl.GetProgramInfoLog)
        except BaseException:
            gl.DeleteProgram(program)
            raise
        finally:
            for shader in shaders:
                gl.DeleteShader(shader)
        return program

    def _uniforms(self, program, names):
        return {name: self.gl.GetUniformLocation(program, name.encode("ascii")) for name in names}

    def identify_renderer(self):
        gl = self.gl
        self.renderer, self.vendor = (
            (gl.GetString(name) or b"").decode(errors="replace") or None
            for name in (0x1F01, 0x1F00)  # GL_RENDERER, GL_VENDOR
        )
        if self.adaptive and is_software_renderer(self.renderer, self.vendor):
            self.software = SoftwareResolution()

    def prepare(self):
        if self.energy_program and self.texture_program:
            return
        if self.renderer is None and self.vendor is None:
            self.identify_renderer()
        gl = self.gl
        self.energy_program = self._link(ENERGY_FRAGMENT, ENERGY_VERTEX)
        self.texture_program = self._link(TEXTURE_FRAGMENT)
        self.energy_uniforms = self._uniforms(self.energy_program, (
            "bounds", "raster_size", "layout_size", "seconds", "opacity",
            "transition", "swell", "theme", "drops[0]",
        ))
        self.texture_uniforms = self._uniforms(self.texture_program, ("bounds", "opacity", "flip_y", "layer"))
        gl.GenVertexArrays(1, c.byref(self.vertex_array))
        gl.GenTextures(len(self.textures), self.textures)
        for texture in self.textures:
            gl.BindTexture(TEXTURE, texture)
            gl.TexParameteri(TEXTURE, 0x2801, 0x2601)  # min/mag: linear
            gl.TexParameteri(TEXTURE, 0x2800, 0x2601)
            gl.TexParameteri(TEXTURE, 0x2802, 0x812F)  # wrap: clamp to edge
            gl.TexParameteri(TEXTURE, 0x2803, 0x812F)
        gl.UseProgram(self.texture_program)
        gl.Uniform1i(self.texture_uniforms["layer"], 0)

    def _draw_texture(self, bounds, opacity, flipped=False):
        gl = self.gl
        gl.Uniform4f(self.texture_uniforms["bounds"], *bounds)
        gl.Uniform1f(self.texture_uniforms["opacity"], opacity)
        gl.Uniform1i(self.texture_uniforms["flip_y"], flipped)
        gl.DrawArrays(TRIANGLE_STRIP, 0, 4)

    def _label(self, index, surface, bounds, opacity):
        gl = self.gl
        gl.BindTexture(TEXTURE, self.textures[index])
        if surface is not self.uploaded[index]:
            width, height = surface.get_width(), surface.get_height()
            surface.flush()
            # Cairo ARGB32 is premultiplied BGRA on little-endian Linux.
            data = surface.get_data()
            pixels = c.c_ubyte.from_buffer(data)
            if (width, height) != self.sizes[index]:
                gl.TexImage2D(TEXTURE, 0, RGBA8, width, height, 0, BGRA, UNSIGNED_BYTE, c.byref(pixels))
                self.sizes[index] = (width, height)
            else:
                gl.TexSubImage2D(TEXTURE, 0, 0, 0, width, height, BGRA, UNSIGNED_BYTE, c.byref(pixels))
            self.uploaded[index] = surface
        self._draw_texture(bounds, opacity)

    def _bind_quality_target(self, size):
        gl = self.gl
        if not self.quality_target:
            gl.GenFramebuffers(1, c.byref(self.quality_target))
        gl.BindFramebuffer(DRAW_FRAMEBUFFER, self.quality_target)
        if size != self.target_size:
            gl.BindTexture(TEXTURE, self.textures[2])
            gl.TexImage2D(TEXTURE, 0, RGBA8, *size, 0, RGBA, UNSIGNED_BYTE, None)
            gl.FramebufferTexture2D(DRAW_FRAMEBUFFER, COLOR_ATTACHMENT, TEXTURE, self.textures[2], 0)
            if gl.CheckFramebufferStatus(DRAW_FRAMEBUFFER) != FRAMEBUFFER_COMPLETE:
                raise RuntimeError("Could not initialize the VoltPulse quality framebuffer")
            self.target_size = size

    def _draw_energy(self, scene, config, physical, reduced, swell, transition):
        gl = self.gl
        uniforms = self.energy_uniforms
        window_buffer = INT()
        if physical != reduced:
            gl.GetIntegerv(DRAW_FRAMEBUFFER_BINDING, c.byref(window_buffer))
        try:
            if physical != reduced:
                self._bind_quality_target(reduced)
            gl.Viewport(0, 0, *reduced)
            gl.UseProgram(self.energy_program)
            gl.Uniform4f(uniforms["bounds"], 0, 0, 1, 1)
            gl.Uniform2f(uniforms["layout_size"], scene.width, scene.height)
            gl.Uniform2f(uniforms["raster_size"], *reduced)
            gl.Uniform1f(uniforms["seconds"], scene.time)
            gl.Uniform1f(uniforms["swell"], swell)
            gl.Uniform1f(uniforms["transition"], transition)
            gl.Uniform1f(uniforms["opacity"], config.opacity)
            gl.Uniform1i(uniforms["theme"], THEME_INDEX[config.theme])
            if config.theme != "nebula_conduit":
                gl.Uniform4fv(uniforms["drops[0]"], 7, _drops(scene, config.theme == "emerald_liquid"))
            gl.DrawArrays(TRIANGLE_STRIP, 0, 4)
        finally:
            if physical != reduced:
                gl.BindFramebuffer(DRAW_FRAMEBUFFER, window_buffer.value)
                gl.Viewport(0, 0, *physical)
        if physical != reduced:
            gl.UseProgram(self.texture_program)
            gl.BindTexture(TEXTURE, self.textures[2])
            self._draw_texture((0, 0, 1, 1), 1, flipped=True)

    def draw(self, width, height, device_scale, elapsed, state, config, exit_progress):
        if width <= 0 or height <= 0:
            return
        gl = self.gl
        self.prepare()
        physical = render_size(width, height, device_scale, "4k")
        reduced = render_size(width, height, device_scale, config.quality)
        if self.software is not None:
            limit = self.software.limit(reduced[1])
            reduced = max(1, round(reduced[0] * limit / reduced[1])), limit
        self.energy_size = reduced
        transition = smooth(elapsed / 0.29) * (1 - smooth(exit_progress))
        gl.Disable(BLEND)
        if not transition:
            gl.ClearColor(0, 0, 0, 0)
            gl.Clear(0x4000)  # color buffer
            return
        gl.BindVertexArray(self.vertex_array)
        gl.ActiveTexture(0x84C0)  # texture unit zero
        theme = RENDERERS[config.theme]
        scene = Scene(elapsed, min(width / 740, height / 1080), width, height, width / 2, height * 0.418)
        swell = (0.42 + 0.58 * ease_out_back(elapsed / ENTER_SECONDS)) * (1 - 0.09 * smooth(exit_progress))
        self._draw_energy(scene, config, physical, reduced, swell, transition)

        gl.UseProgram(self.texture_program)
        gl.Enable(BLEND)
        gl.BlendFunc(1, 0x0303)  # premultiplied source over
        try:
            number, x, y = self.labels.label_surface(scene, theme, "readout", state, device_scale, device_scale)
            self._label(0, number, (
                (scene.x + (x - scene.x) * swell) / width,
                (scene.y + (y - scene.y) * swell) / height,
                number.get_width() * swell / (width * device_scale),
                number.get_height() * swell / (height * device_scale),
            ), transition)
            caption_alpha = smooth((elapsed - 0.16) / 0.29)
            if caption_alpha and ((config.show_zh and config.text_zh) or (config.show_en and config.text_en)):
                copy, x, y = self.labels.label_surface(scene, theme, "caption", config, device_scale, device_scale)
                self._label(1, copy, (
                    x / width, (y + 16 * (1 - caption_alpha) * scene.scale) / height,
                    copy.get_width() / (width * device_scale), copy.get_height() / (height * device_scale),
                ), transition * caption_alpha)
        finally:
            gl.Disable(BLEND)

    def release(self, context_current=True):
        if context_current:
            for program in (self.energy_program, self.texture_program):
                if program:
                    self.gl.DeleteProgram(program)
            if self.vertex_array:
                self.gl.DeleteVertexArrays(1, c.byref(self.vertex_array))
            if self.quality_target:
                self.gl.DeleteFramebuffers(1, c.byref(self.quality_target))
            self.gl.DeleteTextures(len(self.textures), self.textures)
        self.labels.foreground.clear()
        self.uploaded = [None, None]
        self.sizes = [(0, 0), (0, 0)]
        self.target_size = self.energy_size = None
        self.renderer = self.vendor = self.software = None
        self.energy_program = self.texture_program = 0
        self.vertex_array = ID()
        self.quality_target = ID()
        self.textures = (ID * 3)()
