"""Energy channels and liquid motion shared by the relevant themes."""

from functools import lru_cache
import math

import cairo

from .common import RADIUS, TAU, _glow_pattern, halo, mix, smooth, source, stops


def _point(points, t):
    a, b, c, d = points
    s = 1 - t
    return tuple(s ** 3 * a[i] + 3 * s * s * t * b[i] + 3 * s * t * t * c[i] + t ** 3 * d[i]
                 for i in range(2))


def _track(context, points, gradient, power):
    if power >= 0.999:
        context.move_to(*points[0])
        context.curve_to(*points[1], *points[2], *points[3])
    else:
        context.move_to(*points[0])
        for step in range(1, 33):
            context.line_to(*_point(points, power * step / 32))
    context.set_source(gradient)
    context.set_line_width(3.8)
    context.stroke_preserve()
    context.set_line_width(0.95)
    context.stroke()

def _beams(context, points, power, time, phase, tint):
    for beam in range(2):
        head = (time * (0.78 + 0.08 * phase) + phase + beam * 0.53) % 1.16
        head = min(head, power)
        tail = max(0, head - 0.16 + 0.028 * beam)
        if head <= tail or head >= 1.0:
            continue
        start = _point(points, tail)
        end = _point(points, head)
        beam_gradient = cairo.LinearGradient(*start, *end)
        stops(beam_gradient, [(0, tint, 0), (0.64, tint, 0.20), (1, tint, 0.79)])
        context.move_to(*start)
        for step in range(1, 9):
            context.line_to(*_point(points, tail + step / 8 * (head - tail)))
        context.set_source(beam_gradient)
        context.set_line_width(2.3)
        context.stroke()
        halo(context, *end, 8, 24, tint, 0.16)


def _paths(floor, radii):
    for side in (-1, 1):
        for index, radius in enumerate(radii):
            x = side * (24 + index * 22)
            end = (side * radius * 0.8, radius * 0.6)
            yield [(x, floor), (x, floor - 239), (end[0] - side * 72, end[1] + 96), end], index
    yield [(0, floor), (0, floor - 105), (0, floor - 211), (0, 249)], None


def _tracks(context, palette, floor, radii, opacity, arrival):
    gradient = cairo.LinearGradient(0, floor, 0, 132)
    stops(gradient, [(0, palette.high, 0.16 * opacity), (0.28, palette.middle, 0.15 * opacity),
                     (0.65, palette.low, 0.11 * opacity), (1, palette.ice, 0.19 * opacity)])
    center_gradient = cairo.LinearGradient(0, floor, 0, 249)
    stops(center_gradient, [(0, palette.high, 0.18 * opacity),
                            (0.37, palette.middle, 0.07 * opacity), (1, palette.low, 0)])
    for points, index in _paths(floor, radii):
        _track(context, points, center_gradient if index is None else gradient, arrival)
    halo(context, 0, floor - 12, 194, 135, palette.middle, 0.18 * opacity * arrival)


@lru_cache(maxsize=6)
def _track_image(palette, floor, radii, opacity, width, height):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    context = cairo.Context(surface)
    context.scale(width / 462, height / (floor - 110))
    context.translate(231, -110)
    context.set_operator(cairo.OPERATOR_ADD)
    context.set_line_cap(cairo.LINE_CAP_ROUND)
    _tracks(context, palette, floor, radii, opacity, 1.0)
    return surface


def clear_surfaces():
    _track_image.cache_clear()


def conduits(context, scene, palette, radii, opacity):
    floor = scene.floor + 10
    arrival = smooth(scene.time / 0.40)
    if arrival < 1:
        _tracks(context, palette, floor, radii, opacity, arrival)
    else:
        sx, sy = context.user_to_device_distance(1, 1)
        length = floor - 110
        image = _track_image(palette, floor, radii, opacity,
                             max(1, round(462 * sx)), max(1, round(length * sy)))
        _glow_pattern(context, image, 0, 110 + length / 2, 231, length / 2)
    for points, index in _paths(floor, radii):
        phase = 0.46 if index is None else 0.17 + index * 0.27
        _beams(context, points, arrival, scene.time, phase, palette.high if index is None else palette.ice)


DROP_PERIOD = 2.12
DROP_COUNT = 7


def injection(time):
    phase = ((time % DROP_PERIOD) / DROP_PERIOD * DROP_COUNT) % 1
    return math.sin(phase * 12) * math.exp(-phase * 5.1)


@lru_cache(maxsize=32)
def _drop_color(palette, step):
    return mix(palette.high, palette.ice, step / 8)


def droplets(context, scene, palette, width=138):
    floor = scene.floor - 32
    for index in range(DROP_COUNT):
        phase = (scene.time / DROP_PERIOD + index / DROP_COUNT) % 1.0
        drift = math.sin(index * 2.25) * width
        x = drift * (1 - phase * 0.82) + math.sin(phase * 5.5 + index) * 12
        y = floor - (floor - RADIUS + 4) * phase ** 1.41
        opacity = smooth(phase * 12) * smooth((1 - phase) * 16) * smooth(scene.time * 4)
        radius = (2.7 + (index * 3 % 5)) * (1.03 - 0.25 * phase)
        color = _drop_color(palette, round(phase * 8))
        halo(context, x, y + radius, radius * 4.3, radius * 8.8, color, 0.31 * opacity)
        trail = cairo.LinearGradient(x, y + 8 * radius, x, y - radius)
        stops(trail, [(0, color, 0), (0.66, color, 0.12 * opacity), (1, color, 0.72 * opacity)])
        context.move_to(x, y + radius * 7)
        context.curve_to(x - radius * 0.13, y + 2 * radius, x - 2.1 * radius, y - radius, x, y - radius * 1.45)
        context.curve_to(x + 2.1 * radius, y - radius, x + radius * 0.58, y + 2.6 * radius, x, y + radius * 7)
        context.close_path()
        context.set_source(trail)
        context.fill()
        context.arc(x - radius * 0.2, y - radius * 0.44, radius * 0.40, 0, TAU)
        source(context, palette.ice, opacity * 0.86)
        context.fill()


def pool(context, scene, palette, wide=True):
    floor = scene.floor
    span = min(scene.width / scene.scale * 0.49, 528 if wide else 245)
    highest = floor - (62 if wide else 29)
    intensity = smooth(scene.time * 3)
    halo(context, 0, floor, span * 1.17, 125 if wide else 68, palette.high, 0.185 * intensity)

    for index in range(3):
        context.move_to(-span, floor - 2)
        for point in range(1, 65):
            fraction = point / 64
            x = (fraction * 2 - 1) * span
            envelope = math.sin(math.pi * fraction) ** 1.65
            wave = 7.6 * math.sin(fraction * 20 - scene.time * 2.7 + index * 1.8)
            wave += 4.2 * math.cos(fraction * 13 + scene.time * 1.7)
            y = floor - (floor - highest - index * 12 - wave) * envelope
            context.line_to(x, y)
        sheen = cairo.LinearGradient(-span, 0, span, 0)
        stops(sheen, [(0, palette.low, 0), (0.23, palette.high, 0.14 * intensity),
                      (0.51, palette.ice, (0.55 - index * 0.11) * intensity),
                      (0.78, palette.high, 0.16 * intensity), (1, palette.low, 0)])
        if index == 0:
            outline = context.copy_path()
            context.line_to(span, floor + 2)
            context.line_to(-span, floor + 2)
            context.close_path()
            fill = cairo.LinearGradient(0, highest, 0, floor)
            stops(fill, [(0, palette.high, 0.11 * intensity), (0.54, palette.low, 0.15 * intensity),
                         (1, palette.low, 0)])
            context.set_source(fill)
            context.fill()
            context.append_path(outline)
        context.set_source(sheen)
        context.set_line_width(1.15 - 0.18 * index)
        context.stroke()
