"""Validated configuration and atomic, per-user persistence."""

from dataclasses import asdict, dataclass
import json
import logging
import math
import os
from pathlib import Path
import tempfile

from . import THEMES

QUALITY_LABELS = {
    "4k": "超清 4K · 原生分辨率",
    "high": "高清 · 1080p",
    "balanced": "兼容节能 · 720p",
}
QUALITY_HEIGHTS = {"high": 1080, "balanced": 720}

PRESETS = (
    ("默认 · 灵魂发问", "你们的台式机可以快速充电吗", "Can your desktop PC fast-charge?"),
    ("旗舰 · 超级快充", "超级快充已接入 · 能量注入中", "HyperCharge Engaged · Energy Flowing"),
    ("赛博 · 性能满血", "电量满血，效率起飞", "Power Surging · Ready for Takeoff"),
    ("幽默 · 灵魂补能", "别慌，正在给灵魂充电", "Hold On · Recharging the Soul"),
)


def config_home():
    home = Path(os.environ.get("XDG_CONFIG_HOME") or ".")
    return home if home.is_absolute() else Path.home() / ".config"


def config_path():
    return config_home() / "voltpulse" / "config.json"


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class Config:
    theme: str = "hyper_fluid"
    duration: float = 5.5
    opacity: float = 0.88
    all_monitors: bool = False
    dismiss_on_input: bool = True
    text_zh: str = PRESETS[0][1]
    text_en: str = PRESETS[0][2]
    show_zh: bool = True
    show_en: bool = True
    size_zh: int = 29
    size_en: int = 17
    quality: str = "4k"
    show_tray: bool = True

    @classmethod
    def from_dict(cls, data):
        defaults = cls()
        if not isinstance(data, dict):
            return defaults

        def bounded(key, minimum, maximum, allow_zero=False):
            value = data.get(key)
            if type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
                return getattr(defaults, key)
            if allow_zero and value == 0:
                return 0
            return min(maximum, max(minimum, value))

        def boolean(key):
            value = data.get(key)
            return value if isinstance(value, bool) else getattr(defaults, key)

        def copy(key):
            value = data.get(key)
            if not isinstance(value, str):
                return getattr(defaults, key)
            # Each language occupies one line. Ignore embedded control characters.
            value = " ".join(value.splitlines()).replace("\x00", "")
            return value.encode("utf-8", "replace").decode("utf-8")

        theme = data.get("theme")
        quality = data.get("quality")
        return cls(
            theme=theme if isinstance(theme, str) and theme in THEMES else defaults.theme,
            duration=bounded("duration", 2.0, 15.0, allow_zero=True),
            opacity=bounded("opacity", 0.50, 1.00),
            all_monitors=boolean("all_monitors"),
            dismiss_on_input=boolean("dismiss_on_input"),
            text_zh=copy("text_zh"),
            text_en=copy("text_en"),
            show_zh=boolean("show_zh"),
            show_en=boolean("show_en"),
            size_zh=int(bounded("size_zh", 12, 52)),
            size_en=int(bounded("size_en", 10, 38)),
            quality=(quality if isinstance(quality, str) and quality in QUALITY_LABELS
                     else defaults.quality),
            show_tray=boolean("show_tray"),
        )

    @classmethod
    def load(cls, path=None):
        path = config_path() if path is None else Path(path)
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError, RecursionError) as error:
            logging.warning("Cannot read %s: %s", path, error)
            return cls()

    def save(self, path=None):
        path = config_path() if path is None else Path(path)
        atomic_write(path, json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n")
