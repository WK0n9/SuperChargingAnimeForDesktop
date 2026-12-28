from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from voltpulse.config import Config, PRESETS, config_path


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        config = Config()
        self.assertEqual(config.theme, "hyper_fluid")
        self.assertEqual(config.duration, 5.5)
        self.assertEqual(config.opacity, 0.88)
        self.assertEqual((config.text_zh, config.text_en), PRESETS[0][1:])
        self.assertTrue(config.show_zh and config.show_en)

    def test_atomic_round_trip_with_xdg_home(self):
        original = replace(Config(), theme="emerald_liquid", text_zh="超能充能 ⚡",
                           text_en="Custom 100% <go>", show_en=False, duration=0, size_zh=41)
        with tempfile.TemporaryDirectory() as home, patch.dict("os.environ", {"XDG_CONFIG_HOME": home}):
            self.assertEqual(Config.load(), Config())
            original.save()
            self.assertEqual(Config.load(), original)
            self.assertEqual(config_path(), Path(home) / "voltpulse/config.json")
            self.assertEqual(list(config_path().parent.iterdir()), [config_path()])
            data = json.loads(config_path().read_text())
            self.assertEqual(data["text_zh"], original.text_zh)

    def test_validation_accepts_old_partial_files(self):
        self.assertEqual(Config.from_dict({"theme": "nebula_conduit"}),
                         replace(Config(), theme="nebula_conduit"))
        invalid = Config.from_dict({
            "theme": [], "duration": 999, "opacity": float("nan"), "show_zh": "no",
            "size_zh": 10 ** 350, "size_en": -1, "text_zh": "A\nB\x00", "unknown": True,
        })
        self.assertEqual(invalid, replace(Config(), duration=15, size_zh=52, size_en=10, text_zh="A B"))

    def test_corrupted_file_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "config.json"
            path.write_text("broken!")
            with self.assertLogs(level="WARNING"):
                self.assertEqual(Config.load(path), Config())

    def test_v2_defaults_validation_and_roundtrip(self):
        self.assertEqual(Config.from_dict({"theme": "hyper_fluid"}).quality, "4k")
        self.assertTrue(Config.from_dict({}).show_tray)
        invalid = Config.from_dict({"quality": ["4k"], "show_tray": "false"})
        self.assertEqual((invalid.quality, invalid.show_tray), ("4k", True))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            for quality in ("4k", "high", "balanced"):
                config = Config.from_dict({"quality": quality, "show_tray": False})
                config.save(path)
                self.assertEqual(Config.load(path), config)
