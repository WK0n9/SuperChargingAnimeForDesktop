"""HyperFluid: an iridescent liquid ring fed by photons and droplets."""

import math

from .common import Palette, RADIUS, arc, orbit, organic_points, organic_ring, ring_halo
from .energy import conduits, droplets, injection, pool

PALETTE = Palette(
    black=(0.009, 0.010, 0.027), air=(0.025, 0.043, 0.090),
    low=(0.06, 0.93, 0.78), high=(0.25, 0.89, 1.0),
    middle=(0.34, 0.34, 0.98), ice=(0.70, 0.71, 1.0),
)
HARMONICS = ((2, 6.4, 1.7, 0.3), (3, 4.7, -1.9, 0.5),
             (4, 3.1, 2.6, -0.2), (5, 1.7, -2.9, 1.0))


DUST_OPACITY = 0.2


def field(context, scene):
    conduits(context, scene, PALETTE, (RADIUS + 18, RADIUS + 31, RADIUS + 47), 0.86)
    pool(context, scene, PALETTE, wide=False)
    droplets(context, scene, PALETTE, width=75)


def ring(context, time):
    pulse = injection(time)
    ring_halo(context, PALETTE, RADIUS)
    for index, offset in enumerate((18, 31, 47)):
        radius = RADIUS + offset + math.sin(time * 1.9 - index * 0.6) * 1.55 + pulse
        orbit(context, PALETTE, radius, time - index * 0.6, 0.50 - index * 0.10)
    arc(context, RADIUS - 19, 0.25, 2.72, PALETTE.high, 0.7, 0.23)
    points = organic_points(RADIUS, time, HARMONICS, 7.8 * pulse)
    organic_ring(context, PALETTE, points, time, 3.4)
