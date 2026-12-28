#!/usr/bin/env python3
"""Render the three VoltPulse approval stills without a display server."""

import argparse
from dataclasses import replace
from pathlib import Path
import re
import sys

import cairo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltpulse.config import Config
from voltpulse.power import PowerState
from voltpulse.themes import RENDERERS, render


def image_size(value):
    match = re.fullmatch(r"([0-9]{1,5})[xX]([0-9]{1,5})", value)
    if match:
        width, height = map(int, match.groups())
        if 1 <= width <= 16384 and 1 <= height <= 16384 and width * height <= 64_000_000:
            return width, height
    raise argparse.ArgumentTypeError("expected a supported size such as 3840x2160")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".preview_renders")
    parser.add_argument("--size", type=image_size, default=(1920, 1080), metavar="WIDTHxHEIGHT",
                        help="output size in pixels (default: 1920x1080)")
    args = parser.parse_args()
    width, height = args.size
    args.output.mkdir(parents=True, exist_ok=True)
    state = PowerState(connected=True, percent=96, watts=65, charging=True)
    for name in RENDERERS:
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        render(cairo.Context(surface), width, height, 1.8, state, replace(Config(), theme=name))
        path = args.output / f"{name}.png"
        surface.write_to_png(str(path))
        print(path)


if __name__ == "__main__":
    main()
