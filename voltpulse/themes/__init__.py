"""Display-independent renderer used by GTK and the PNG preview tool."""

import math

import cairo

from ..config import QUALITY_HEIGHTS
from . import emerald_liquid, hyper_fluid, nebula_conduit
from .common import Scene, background, caption, dust, ease_out_back, readout, smooth

RENDERERS = {
    "hyper_fluid": hyper_fluid,
    "emerald_liquid": emerald_liquid,
    "nebula_conduit": nebula_conduit,
}
ENTER_SECONDS = 0.45
FADE_SECONDS = 0.60


def animation_progress(now, started_at, fade_at, duration):
    elapsed = max(0.0, now - started_at)
    if fade_at is None and duration and elapsed >= duration - FADE_SECONDS:
        fade_at = started_at + duration - FADE_SECONDS
    exit_progress = 0.0 if fade_at is None else (now - fade_at) / FADE_SECONDS
    return elapsed, fade_at, exit_progress


class EffectsPlane:
    """Bound the live glow raster while keeping foreground typography at device resolution."""

    def __init__(self):
        self.surface = None
        self.software_resolution = None
        self.foreground = {}

    def label_surface(self, scene, theme, kind, value, device_x, device_y):
        bounds = (-151, -158, 151, 120) if kind == "readout" else (-835, 185, 835, 502)
        rollout = round(scene.time * 60) if kind == "readout" and scene.time < ENTER_SECONDS else None
        key = (scene.width, scene.height, theme, value, device_x, device_y, rollout)
        current = self.foreground.get(kind)
        if current is None or current[0] != key:
            left, top, right, bottom = bounds
            x = max(0, math.floor(scene.x + left * scene.scale))
            y = max(0, math.floor(scene.y + top * scene.scale))
            width = min(scene.width, math.ceil(scene.x + right * scene.scale)) - x
            height = min(scene.height, math.ceil(scene.y + bottom * scene.scale)) - y
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, math.ceil(width * device_x)),
                                         max(1, math.ceil(height * device_y)))
            surface.set_device_scale(device_x, device_y)
            context = cairo.Context(surface)
            font_options = cairo.FontOptions()
            font_options.set_antialias(cairo.ANTIALIAS_GRAY)
            context.set_font_options(font_options)
            context.translate(-x, -y)
            _transform(context, scene)
            if kind == "readout":
                readout(context, theme.PALETTE, value, scene.time, minimal=theme is nebula_conduit)
            else:
                caption(context, Scene(ENTER_SECONDS, scene.scale, scene.width, scene.height,
                                       scene.x, scene.y), theme.PALETTE, value)
            current = (key, surface, x, y)
            self.foreground[kind] = current
        return current[1:]

    def label(self, target, scene, theme, kind, value):
        device_x, device_y = target.get_target().get_device_scale()
        surface, x, y = self.label_surface(scene, theme, kind, value, device_x, device_y)
        target.set_operator(cairo.OPERATOR_OVER)
        target.set_source_surface(surface, x, y)
        target.paint()

    def draw(self, target, scene, theme, swell, transition, quality):
        # The energy artwork lies inside a common center strip, including its outer dust.
        strip = min(scene.width, math.ceil(1250 * scene.scale))
        left = math.floor((scene.width - strip) / 2)
        device_x, device_y = target.get_target().get_device_scale()
        height_limit = QUALITY_HEIGHTS.get(quality, 2160)
        if self.software_resolution is not None:
            height_limit = self.software_resolution.limit(min(height_limit, round(scene.height * device_y)))
        resolution = min(1.0, height_limit / (scene.height * device_y))
        width = max(1, round(strip * device_x * resolution))
        height = max(1, round(scene.height * device_y * resolution))
        if (self.surface is None or self.surface.get_width() != width
                or self.surface.get_height() != height):
            self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(self.surface)
        context.set_operator(cairo.OPERATOR_CLEAR)
        context.paint()
        context.scale(width / strip, height / scene.height)
        context.translate(-left, 0)
        _effects(context, scene, theme, swell)

        target.save()
        scale = scene.scale
        box = 347 * scale
        pool_width = (624 if theme is emerald_liquid else 297) * scale
        pool_top = round(scene.height - 134 * scale)
        rail_top = round(scene.y + 335 * scale)
        target.rectangle(round(scene.x - box), round(scene.y - box),
                         round(2 * box), round(2 * box))
        target.rectangle(round(scene.x - 248 * scale), rail_top,
                         round(496 * scale), scene.height - rail_top)
        target.rectangle(round(scene.x - pool_width), pool_top,
                         round(2 * pool_width), scene.height - pool_top)
        target.clip()
        target.translate(left, 0)
        target.scale(strip / width, scene.height / height)
        target.set_source_surface(self.surface)
        target.get_source().set_filter(cairo.FILTER_BILINEAR if resolution < 1 else cairo.FILTER_NEAREST)
        target.set_operator(cairo.OPERATOR_OVER)
        if transition < 1:
            target.paint_with_alpha(transition)
        else:
            target.paint()
        target.restore()


def _transform(context, scene):
    context.translate(scene.x, scene.y)
    context.scale(scene.scale, scene.scale)


def _effects(context, scene, theme, swell):
    _transform(context, scene)
    context.set_line_cap(cairo.LINE_CAP_ROUND)
    context.set_line_join(cairo.LINE_JOIN_ROUND)
    context.set_operator(cairo.OPERATOR_ADD)
    theme.field(context, scene)
    context.scale(swell, swell)
    theme.ring(context, scene.time)


def render(context, width, height, elapsed, state, config, exit_progress=0.0, effects_plane=None):
    theme = RENDERERS[config.theme]
    scene = Scene(elapsed, min(width / 740, height / 1080), width, height, width / 2, height * 0.418)
    transition = smooth(elapsed / 0.29) * (1 - smooth(exit_progress))
    if transition <= 0 or scene.scale <= 0:
        if effects_plane is not None:
            context.save()
            context.set_operator(cairo.OPERATOR_CLEAR)
            context.paint()
            context.restore()
        return
    swell = (0.42 + 0.58 * ease_out_back(elapsed / ENTER_SECONDS)) * (1 - 0.09 * smooth(exit_progress))

    context.save()
    context.set_operator(cairo.OPERATOR_OVER)
    background(context, scene, theme.PALETTE, config.opacity, transition,
               replace_target=effects_plane is not None)

    context.save()
    _transform(context, scene)
    context.set_operator(cairo.OPERATOR_ADD)
    dust(context, theme.PALETTE, scene.time if theme is not emerald_liquid else scene.time * 0.6,
         scene.width / scene.scale, theme.DUST_OPACITY * transition)
    context.restore()

    if effects_plane is not None:
        effects_plane.draw(context, scene, theme, swell, transition, config.quality)
    else:
        context.save()
        if transition < 1:
            context.push_group()
        _effects(context, scene, theme, swell)
        if transition < 1:
            context.pop_group_to_source()
            context.paint_with_alpha(transition)
        context.restore()

    if effects_plane is not None and transition == 1 and elapsed >= ENTER_SECONDS:
        effects_plane.label(context, scene, theme, "readout", state)
        effects_plane.label(context, scene, theme, "caption", config)
        context.restore()
        return

    _transform(context, scene)
    if transition < 1:
        width_limit = min(scene.width / scene.scale, 1280)
        context.rectangle(-width_limit / 2, -160, width_limit, 630)
        context.clip()
        context.push_group()
    context.set_operator(cairo.OPERATOR_OVER)
    context.save()
    context.scale(swell, swell)
    readout(context, theme.PALETTE, state, elapsed, minimal=theme is nebula_conduit)
    context.restore()
    caption(context, scene, theme.PALETTE, config)
    if transition < 1:
        context.pop_group_to_source()
        context.paint_with_alpha(transition)
    context.restore()
