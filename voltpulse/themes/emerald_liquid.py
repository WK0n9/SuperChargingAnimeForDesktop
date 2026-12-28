"""Liquid Emerald: luminescent fluid, wave crests, and rising droplets."""

import cairo

from .common import Palette, RADIUS, arc, organic_points, organic_ring, ring_halo, spline, stops
from .energy import droplets, injection, pool

PALETTE = Palette(
    black=(0.004, 0.009, 0.007), air=(0.009, 0.040, 0.027),
    low=(0.0, 1.0, 0.165), high=(0.118, 0.961, 0.416),
    middle=(0.008, 0.62, 0.29), ice=(0.62, 1.0, 0.76),
)
HARMONICS = ((2, 8.3, 1.25, 0.9), (3, 6.2, -1.6, 0.5),
             (4, 4.5, 2.0, -0.6), (5, 2.7, -2.75, 1.2))


DUST_OPACITY = 0.105


def field(context, scene):
    pool(context, scene, PALETTE)
    droplets(context, scene, PALETTE)


def ring(context, time):
    pulse = injection(time)
    ring_halo(context, PALETTE, RADIUS, 0.82)
    arc(context, RADIUS + 25 + pulse * 3.4, 0.07, 3.05, PALETTE.high, 0.85, 0.13)
    points = organic_points(RADIUS, time, HARMONICS, pulse * 12)
    organic_ring(context, PALETTE, points, time * 0.72, 7.2)

    edge = organic_points(RADIUS - 5, time + 0.36, HARMONICS, pulse * 9)
    for start in (5, 29, 53, 69):
        spline(context, edge, start, 13)
        pattern = cairo.LinearGradient(*edge[start], *edge[(start + 13) % len(edge)])
        stops(pattern, [(0, PALETTE.high, 0), (0.40, PALETTE.low, 0.58),
                        (0.72, PALETTE.ice, 0.42), (1, PALETTE.high, 0)])
        context.set_source(pattern)
        context.set_line_width(4.8)
        context.stroke()
