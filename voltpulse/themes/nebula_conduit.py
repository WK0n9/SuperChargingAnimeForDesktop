"""Nebula Conduit: measured symmetry and a blue-to-magenta neon core."""

import math

import cairo

from .common import Palette, RADIUS, TAU, arc, halo, orbit, ring_halo, source, stops
from .energy import conduits

PALETTE = Palette(
    black=(0.0196, 0.0157, 0.0549), air=(0.039, 0.032, 0.110),
    low=(0.22, 0.482, 1.0), high=(0.91, 0.475, 0.976),
    middle=(0.576, 0.20, 0.918), ice=(0.59, 0.72, 1.0),
)
RADII = (RADIUS + 18, RADIUS + 33, RADIUS + 50)


DUST_OPACITY = 0.12


def field(context, scene):
    conduits(context, scene, PALETTE, RADII, 1.0)


def ring(context, time):
    ring_halo(context, PALETTE, RADIUS, 1.15)
    for index, radius in enumerate(RADII):
        orbit(context, PALETTE, radius, time + index * 0.6, 0.61 - index * 0.13)
    pattern = cairo.LinearGradient(-190, -154, 190, 161)
    stops(pattern, [(0, PALETTE.low, 0.99), (0.39, PALETTE.low, 0.99),
                    (0.68, PALETTE.middle, 0.97), (1, PALETTE.high, 0.99)])
    context.arc(0, 0, RADIUS, 0, TAU)
    for width, opacity in ((62, 0.045), (34, 0.12), (16, 0.28)):
        source(context, PALETTE.middle, opacity)
        context.set_line_width(width)
        context.stroke_preserve()
    context.set_source(pattern)
    context.set_line_width(6.0)
    context.stroke()
    for offset, color in ((0, PALETTE.ice), (math.pi, PALETTE.high)):
        head = time * 2.28 + offset
        for section in range(8):
            start = head - 0.83 + section * 0.103
            arc(context, RADIUS, start, start + 0.12, color, 1.15 + section * 0.26, 0.064 * (section + 1))
        halo(context, RADIUS * math.cos(head), RADIUS * math.sin(head), 28, 28, color, 0.22)
