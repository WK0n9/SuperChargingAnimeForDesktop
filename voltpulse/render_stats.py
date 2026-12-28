"""Per-monitor frame timing and software effects resolution."""

from collections import deque
from dataclasses import dataclass

SOFTWARE_RENDERERS = ("llvmpipe", "softpipe", "swrast", "software rasterizer", "swiftshader")
SOFTWARE_HEIGHTS = (1080, 720, 540, 360)


def is_software_renderer(renderer, vendor):
    identity = f"{renderer} {vendor}".lower()
    return any(name in identity for name in SOFTWARE_RENDERERS)


class SoftwareResolution:
    """Limit the software effects layer with hysteresis around the frame budget."""

    def __init__(self):
        self.heights = ()
        self.index = 0
        self.load = None
        self.slow = self.fast = 0

    def limit(self, height):
        ceiling = min(height, SOFTWARE_HEIGHTS[0])
        if not self.heights or ceiling != self.heights[0]:
            self.heights = (ceiling, *(step for step in SOFTWARE_HEIGHTS if step < ceiling))
            self.index = 0
            self.load = None
            self.slow = self.fast = 0
        return self.heights[self.index]

    def record(self, work, interval, budget):
        if len(self.heights) < 2:
            return
        # Frame delivery also covers asynchronous software GL and GTK's own
        # presentation work outside the application's render callback.
        load = max(work / budget, (interval or 0) / (budget * 1.28))
        self.load = load if self.load is None else self.load * 0.82 + load * 0.18
        self.slow = self.slow + 1 if self.load > 1.12 else 0
        self.fast = self.fast + 1 if self.load < 0.86 and work < budget * 0.68 else 0
        if self.slow >= 8 and self.index < len(self.heights) - 1:
            self.index += 1
            self.load = None
            self.slow = self.fast = 0
        elif self.fast >= 90 and self.index > 0:
            self.index -= 1
            self.load = None
            self.slow = self.fast = 0


@dataclass(frozen=True)
class GLXTiming:
    clock: str
    swap_interval: int | None
    pace: float
    fence: float
    draw: float
    swap: float
    fence_skips: int


class FrameStats:
    def __init__(self, monitor, refresh_millihz):
        self.monitor = monitor
        self.budget = 1 / min(60, (refresh_millihz or 60000) / 1000)
        self.samples = deque()
        self.set_backend(None)

    def set_backend(self, backend):
        self.backend = backend
        self.samples.clear()
        self.frames = 0
        self.first_frame = None
        self.renderer = self.vendor = self.energy_size = None

    def _trim(self, now):
        while self.samples and self.samples[0][0] <= now - 1:
            self.samples.popleft()

    def record(self, started, finished, energy_size, renderer=None, vendor=None, software=None, glx=None):
        interval = finished - self.samples[-1][0] if self.samples else None
        work = finished - started
        if self.first_frame is None:
            self.first_frame = finished
        self.samples.append((finished, work, glx))
        self.frames += 1
        self._trim(finished)
        self.renderer, self.vendor, self.energy_size = renderer, vendor, energy_size
        if software is not None:
            software.record(work, interval, self.budget)

    def snapshot(self, now, phase=None):
        self._trim(now)
        count = len(self.samples)
        fps = 0.0
        if self.first_frame is not None:
            span = now - self.first_frame
            if span >= 1:
                fps = float(count)
            elif span > 0 and count > 1:
                fps = (count - 1) / span
        stats = {
            "monitor": self.monitor,
            "backend": self.backend,
            "gl_renderer": self.renderer,
            "gl_vendor": self.vendor,
            "fps": round(fps, 1),
            "mean_frame_ms": round(1000 * sum(work for _, work, _ in self.samples) / count, 2) if count else None,
            "energy_size": self.energy_size,
            "frames": self.frames,
        }
        if self.backend == "x11-glx":
            details = [sample for _, _, sample in self.samples if sample is not None]
            stats["glx"] = self._glx_snapshot(details, phase, now)
        return stats

    @staticmethod
    def _glx_snapshot(details, phase, now):
        values = {}
        if details:
            values.update(clock=details[-1].clock, swap_interval=details[-1].swap_interval)
            for name in ("pace", "fence", "draw", "swap"):
                durations = [getattr(sample, name) for sample in details]
                values[f"mean_{name}_ms"] = round(1000 * sum(durations) / len(durations), 2)
                values[f"max_{name}_ms"] = round(1000 * max(durations), 2)
            values["fence_skips"] = sum(sample.fence_skips for sample in details)
        if phase is not None and now - phase[1] >= 0.025:
            values["busy_phase"] = phase[0]
            values["busy_ms"] = round(1000 * (now - phase[1]), 2)
        return values
