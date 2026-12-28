"""Cairo geometry and Pango typography for the charging scenes."""

from dataclasses import dataclass
from functools import lru_cache
import math

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
gi.require_foreign("cairo")
from gi.repository import Pango, PangoCairo

TAU = math.tau
RADIUS = 211
TOP = -math.pi / 2
SAMPLES = 80
ANGLES = tuple(i * TAU / SAMPLES for i in range(SAMPLES))
DIRECTIONS = tuple((math.cos(angle), math.sin(angle)) for angle in ANGLES)
NEAR_WHITE = (0.94, 0.985, 1.0)


@dataclass(frozen=True)
class Palette:
    black: tuple
    air: tuple
    low: tuple
    high: tuple
    middle: tuple
    ice: tuple


@dataclass(frozen=True)
class Scene:
    time: float
    scale: float
    width: float
    height: float
    x: float
    y: float

    @property
    def floor(self):
        return (self.height - self.y) / self.scale


def clamp(value):
    return min(1.0, max(0.0, value))


def smooth(value):
    value = clamp(value)
    return value * value * (3 - 2 * value)


def ease_out(value):
    return 1 - (1 - clamp(value)) ** 3


def ease_out_back(value):
    value = clamp(value) - 1
    return 1 + 2.70158 * value ** 3 + 1.70158 * value ** 2


def mix(first, second, ratio):
    return tuple(a + (b - a) * ratio for a, b in zip(first, second))


def source(context, color, alpha=1.0):
    context.set_source_rgba(*color, alpha)


def stops(pattern, entries):
    for offset, color, alpha in entries:
        pattern.add_color_stop_rgba(offset, *color, alpha)
    return pattern


@lru_cache(maxsize=3)
def _backdrop(width, height, center_x, center_y, scale, palette, opacity, device_x, device_y):
    # A diffuse gradient needs little sampling resolution. Expand it once to the
    # native device size so live GTK draws get a direct blit even on HiDPI.
    sample = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, (width + 3) // 4),
                                max(1, (height + 3) // 4))
    context = cairo.Context(sample)
    context.scale(sample.get_width() / width, sample.get_height() / height)
    context.translate(center_x, center_y)
    context.scale(scale * 1.38, scale)
    pattern = cairo.RadialGradient(0, 25, 65, 0, 25, 660)
    edge = mix(palette.black, (0, 0, 0), clamp((opacity - 0.92) / 0.08))
    stops(pattern, [(0, palette.air, opacity), (0.50, mix(edge, palette.air, 0.28), opacity),
                    (1, edge, opacity)])
    context.set_source(pattern)
    context.paint()

    pixels_x, pixels_y = math.ceil(width * device_x), math.ceil(height * device_y)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, pixels_x, pixels_y)
    context = cairo.Context(surface)
    context.set_operator(cairo.OPERATOR_SOURCE)
    context.scale(pixels_x / sample.get_width(), pixels_y / sample.get_height())
    context.set_source_surface(sample)
    context.get_source().set_extend(cairo.EXTEND_PAD)
    context.get_source().set_filter(cairo.FILTER_NEAREST)
    context.paint()
    surface.set_device_scale(device_x, device_y)
    return surface


def background(context, scene, palette, opacity, transition, replace_target=False):
    device_x, device_y = context.get_target().get_device_scale()
    surface = _backdrop(int(scene.width), int(scene.height), scene.x, scene.y, scene.scale,
                        palette, opacity, device_x, device_y)
    if replace_target:
        context.set_operator(cairo.OPERATOR_SOURCE)
    context.set_source_surface(surface)
    if transition == 1:
        context.paint()
    elif replace_target:
        context.push_group()
        context.paint_with_alpha(transition)
        context.pop_group_to_source()
        context.paint()
    else:
        context.paint_with_alpha(transition)
    context.set_operator(cairo.OPERATOR_OVER)


@lru_cache(maxsize=64)
def _radial_glow(color):
    size = 96
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    context = cairo.Context(surface)
    half = size / 2
    pattern = cairo.RadialGradient(half, half, 0, half, half, half)
    stops(pattern, [(0, color, 1), (0.45, color, 0.43), (1, color, 0)])
    context.set_source(pattern)
    context.paint()
    return surface


def _glow_pattern(context, surface, x, y, horizontal, vertical, opacity=1.0):
    factor_x = surface.get_width() / (horizontal * 2)
    factor_y = surface.get_height() / (vertical * 2)
    pattern = cairo.SurfacePattern(surface)
    pattern.set_matrix(cairo.Matrix(factor_x, 0, 0, factor_y, (horizontal - x) * factor_x,
                                    (vertical - y) * factor_y))
    pattern.set_filter(cairo.FILTER_BILINEAR)
    context.save()
    context.rectangle(x - horizontal, y - vertical, 2 * horizontal, 2 * vertical)
    context.clip()
    context.set_source(pattern)
    if opacity == 1.0:
        context.paint()
    else:
        context.paint_with_alpha(opacity)
    context.restore()


def halo(context, x, y, horizontal, vertical, color, opacity):
    if opacity <= 0:
        return
    _glow_pattern(context, _radial_glow(color), x, y, horizontal, vertical, opacity)


def arc(context, radius, start, end, color, width, alpha):
    context.arc(0, 0, radius, start, end)
    source(context, color, alpha)
    context.set_line_width(width)
    context.stroke()


@lru_cache(maxsize=4)
def _ring_glow(palette, radius, opacity):
    extent = radius + 103
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, extent, extent)
    context = cairo.Context(surface)
    context.scale(0.5, 0.5)
    context.translate(extent, extent)
    pattern = cairo.RadialGradient(0, 0, radius - 76, 0, 0, extent)
    stops(pattern, [(0, palette.low, 0), (0.27, palette.low, 0.035 * opacity),
                    (0.43, palette.high, 0.15 * opacity), (0.53, palette.middle, 0.10 * opacity),
                    (0.73, palette.middle, 0.027 * opacity), (1, palette.middle, 0)])
    context.set_source(pattern)
    context.paint()
    return surface


def ring_halo(context, palette, radius, opacity=1.0):
    extent = radius + 103
    _glow_pattern(context, _ring_glow(palette, radius, opacity), 0, 0, extent, extent)


def release_surfaces():
    _backdrop.cache_clear()
    _radial_glow.cache_clear()
    _ring_glow.cache_clear()


def orbit(context, palette, radius, time, opacity):
    arc(context, radius, 0, TAU, palette.middle, 0.75, opacity * 0.40)
    arc(context, radius, time * 0.34 - 1.7, time * 0.34 - 0.53, palette.high, 0.9, opacity)
    arc(context, radius, time * 0.34 + 1.55, time * 0.34 + 2.3, palette.ice, 0.8, opacity * 0.73)


def dust(context, palette, time, width, opacity):
    for number in range(62):
        angle = (number * 2.399963 + 0.010 * time) % TAU
        radius = 238 + (number * 1597 % 237)
        x = 1.48 * radius * math.cos(angle)
        y = radius * math.sin(angle)
        if abs(x) > width * 0.49 or (y > 274 and abs(x) < 330):
            continue
        intensity = 0.48 + 0.52 * math.sin(number * 7.7 + time * (0.7 + number % 4 * 0.2)) ** 2
        size = 0.53 + number % 4 * 0.24
        context.arc(x, y, size, 0, TAU)
        source(context, palette.ice if number % 6 == 0 else palette.middle, opacity * intensity)
        context.fill()


def organic_points(radius, time, amplitudes, impulse=0):
    points = []
    for i, angle in enumerate(ANGLES):
        offset = sum(amplitude * math.sin(order * angle + speed * time + phase)
                     for order, amplitude, speed, phase in amplitudes)
        bottom = math.remainder(angle - math.pi / 2, TAU)
        offset += impulse * math.exp(-bottom * bottom * 6.0)
        x, y = DIRECTIONS[i]
        points.append(((radius + offset) * x, (radius + offset) * y))
    return points


def spline(context, points, start=0, length=None):
    count = len(points)
    context.move_to(*points[start % count])
    segments = count if length is None else length
    for index in range(start, start + segments):
        a, b, c, d = (points[(index + offset) % count] for offset in (-1, 0, 1, 2))
        context.curve_to(b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6,
                         c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6, *c)
    if length is None:
        context.close_path()


def organic_ring(context, palette, points, time, width):
    spline(context, points)
    gradient = cairo.LinearGradient(-195, -150, 192, 181)
    stops(gradient, [(0, palette.high, 0.93), (0.29, palette.low, 0.89),
                     (0.58, palette.middle, 0.94), (0.81, palette.ice, 0.96),
                     (1, palette.high, 0.92)])
    for weight, alpha in ((24, 0.025), (12, 0.06), (5, 0.15)):
        source(context, palette.middle, alpha)
        context.set_line_width(width * weight)
        context.stroke_preserve()
    context.set_source(gradient)
    context.set_line_width(width)
    context.stroke()

    # Length and taper are expressed in spline spans so the highlights track the ring.
    for shift, tint in ((0, palette.ice), (SAMPLES // 2, palette.high)):
        head = int(time * 24 + shift) % SAMPLES
        for span in range(5):
            spline(context, points, head - 15 + span * 3, 3)
            source(context, tint, (span + 1) * 0.14)
            context.set_line_width(width * (0.63 + span * 0.19))
            context.stroke()
        x, y = points[head]
        halo(context, x, y, 25, 25, tint, 0.24)


def bolt(context, palette, y):
    context.save()
    context.translate(0, y)
    halo(context, 0, 0, 52, 43, palette.high, 0.14)
    points = [(6, -25), (-17, 3), (-3, 3), (-8, 24), (17, -6), (3, -6)]
    context.move_to(*points[0])
    for point in points[1:]:
        context.line_to(*point)
    context.close_path()
    source(context, NEAR_WHITE, 0.94)
    context.fill()
    context.restore()


def _text(context, value, font, size, tracking=0, width=None):
    layout = PangoCairo.create_layout(context)
    font_options = cairo.FontOptions()
    font_options.set_antialias(cairo.ANTIALIAS_GRAY)
    PangoCairo.context_set_font_options(layout.get_context(), font_options)
    description = Pango.FontDescription.from_string(font)
    description.set_absolute_size(round(size * Pango.SCALE))
    layout.set_font_description(description)
    layout.set_text(value, -1)
    layout.set_single_paragraph_mode(True)
    if tracking:
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_letter_spacing_new(round(tracking * Pango.SCALE)))
        layout.set_attributes(attributes)
    if width is not None:
        layout.set_width(int(width * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_alignment(Pango.Alignment.CENTER)
    return layout


def _label(context, layout, x, y, color, opacity):
    _, logical = layout.get_extents()
    context.move_to(x - (logical.x + logical.width * 0.5) / Pango.SCALE,
                    y - (logical.y + logical.height * 0.5) / Pango.SCALE)
    source(context, color, opacity)
    PangoCairo.show_layout(context, layout)


def status_badge(state):
    if state.connected and not state.charging and state.percent is not None:
        return "超级充电 · 已接通电源", "AC POWER CONNECTED"
    if state.watts is not None and state.watts >= 0.5:
        watts = f"{state.watts:.0f}W"
        if state.watts >= 45:
            return f"超级快充 · {watts}", f"HYPER CHARGE · {watts}"
        if state.watts >= 18:
            return f"快速充电 · {watts}", f"FAST CHARGE · {watts}"
        if state.charging:
            return f"正在充电 · {watts}", f"CHARGING · {watts}"
    if state.charging:
        return "正在充电", "CHARGING"
    if state.connected:
        return "超级充电 · 已接通电源", "AC POWER CONNECTED"
    return "预览动画", "CHARGING PREVIEW"


def readout(context, palette, state, elapsed, minimal=False):
    font = "Sans Light"
    if not minimal:
        bolt(context, palette, -109)
    target = state.percent
    value = "—" if target is None else str(round(target * ease_out(elapsed / 0.43)))
    number = _text(context, value, font, 119 if minimal else 114, -4)
    mark = _text(context, "%", font, 36)
    number_width = number.get_size()[0] / Pango.SCALE
    mark_width = mark.get_size()[0] / Pango.SCALE
    mark_offset = mark_width + 10 if target is not None else 0
    y = -10 if minimal else -11
    halo(context, 0, y, 150, 88, palette.middle, 0.087)
    _label(context, number, -mark_offset / 2, y, NEAR_WHITE, 0.98)
    if mark_offset:
        _label(context, mark, (number_width + 10) / 2, y + 18, NEAR_WHITE, 0.80)
    chinese, english = status_badge(state)
    if minimal:
        _label(context, _text(context, english, "Sans Medium", 12, 2.0),
               0, 82, mix(NEAR_WHITE, palette.ice, 0.42), 0.78)
    else:
        _label(context, _text(context, chinese, "Noto Sans CJK SC", 16, 1.45),
               0, 76, mix(NEAR_WHITE, palette.ice, 0.32), 0.87)
        _label(context, _text(context, english, "Sans Medium", 10, 2.05),
               0, 103, NEAR_WHITE, 0.54)


@lru_cache(maxsize=3)
def _caption_shade(color):
    size = 128
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    context = cairo.Context(surface)
    half = size / 2
    pattern = cairo.RadialGradient(half, half, 0, half, half, half)
    stops(pattern, [(0, color, 0.44), (0.50, color, 0.30), (0.78, color, 0.12), (1, color, 0)])
    context.set_source(pattern)
    context.paint()
    return surface


def caption(context, scene, palette, config):
    zh = config.text_zh if config.show_zh else ""
    en = config.text_en if config.show_en else ""
    if not (zh or en):
        return
    width = min(1070, scene.width / scene.scale - 64)
    opacity = smooth((scene.time - 0.16) / 0.29)
    y = RADIUS * 1.45 + 16 * (1 - opacity)
    # Fit the feather to the actual strings to preserve the rails at the sides.
    zh_layout = _text(context, zh, "Noto Sans CJK SC Medium", config.size_zh, 2.0) if zh else None
    en_layout = _text(context, en, "Sans", config.size_en, 1.65) if en else None
    used_width = min(width, max(layout.get_size()[0] / Pango.SCALE
                               for layout in (zh_layout, en_layout) if layout is not None))
    spacing = (config.size_zh + config.size_en) * 0.67 + 7
    plate_center = y + spacing * 0.46 if zh and en else y
    plate_height = spacing * 0.68 + 54 if zh and en else max(config.size_zh, config.size_en) + 38

    _glow_pattern(context, _caption_shade(palette.black), 0, plate_center,
                  used_width * 0.68 + 116, plate_height, opacity)

    if zh_layout is not None:
        zh_render = _text(context, zh, "Noto Sans CJK SC Medium", config.size_zh, 2.0, width)
        _label(context, zh_render, 0, y + 1.8, (0, 0, 0), 0.52 * opacity)
        _label(context, zh_render, 0, y, NEAR_WHITE, 0.96 * opacity)
    if en_layout is not None:
        line_y = y + spacing if zh else y
        en_render = _text(context, en, "Sans", config.size_en, 1.65, width)
        halo(context, 0, line_y, used_width * 0.58 + 20, 26, palette.middle, 0.065 * opacity)
        _label(context, en_render, 0, line_y + 1.4, (0, 0, 0), 0.48 * opacity)
        _label(context, en_render, 0, line_y, mix(NEAR_WHITE, palette.ice, 0.28), 0.76 * opacity)
