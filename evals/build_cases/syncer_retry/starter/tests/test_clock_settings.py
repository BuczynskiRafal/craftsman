import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from syncer import ConfigError, FakeClock, FakeSleeper, Settings, load_settings, ms_to_seconds, seconds_to_ms
from syncer.clock import SystemClock, SystemSleeper


class ClockTests(unittest.TestCase):
    def test_ms_to_seconds(self) -> None:
        self.assertEqual(ms_to_seconds(1500), 1.5)
        self.assertEqual(ms_to_seconds(0), 0.0)
        with self.assertRaises(TypeError):
            ms_to_seconds(1.5)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            ms_to_seconds(True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            ms_to_seconds(-1)

    def test_seconds_to_ms_rounds(self) -> None:
        self.assertEqual(seconds_to_ms(0.0015), 2)
        self.assertEqual(seconds_to_ms(2), 2000)

    def test_fake_clock(self) -> None:
        clock = FakeClock(start_ms=500)
        self.assertEqual(clock.monotonic_ms(), 500)
        clock.advance_ms(250)
        self.assertEqual(clock.monotonic_ms(), 750)
        self.assertEqual(clock.now_utc(), datetime(2030, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=250))
        with self.assertRaises(ValueError):
            clock.advance_ms(-1)

    def test_fake_clock_requires_aware_start(self) -> None:
        with self.assertRaises(ValueError):
            FakeClock(start_utc=datetime(2030, 1, 1))

    def test_fake_sleeper_takes_seconds_and_drives_clock(self) -> None:
        clock = FakeClock()
        sleeper = FakeSleeper(clock)
        sleeper.sleep(0.25)
        sleeper.sleep(ms_to_seconds(1000))
        self.assertEqual(sleeper.calls, [0.25, 1.0])
        self.assertEqual(clock.monotonic_ms(), 1250)
        self.assertAlmostEqual(sleeper.total_seconds, 1.25)
        with self.assertRaises(ValueError):
            sleeper.sleep(-0.1)

    def test_system_clock_and_sleeper(self) -> None:
        clock = SystemClock()
        first = clock.monotonic_ms()
        SystemSleeper().sleep(0)
        self.assertGreaterEqual(clock.monotonic_ms(), first)
        self.assertIsNotNone(clock.now_utc().tzinfo)


class SettingsTests(unittest.TestCase):
    def test_defaults_are_milliseconds(self) -> None:
        s = Settings()
        self.assertEqual(s.request_timeout_ms, 30_000)
        self.assertEqual(s.connect_timeout_ms, 5_000)
        self.assertEqual(s.op_spacing_ms, 0)

    def test_rejects_floats_bools_and_negatives(self) -> None:
        for bad in ({"request_timeout_ms": 1.5}, {"op_spacing_ms": True}, {"op_spacing_ms": -1},
                    {"request_timeout_ms": 0}, {"pool_max_idle": "2"}):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                Settings(**bad)  # type: ignore[arg-type]

    def test_from_mapping_rejects_unknown_keys(self) -> None:
        with self.assertRaises(ConfigError):
            Settings.from_mapping({"request_timeout": 30})

    def test_replace(self) -> None:
        s = Settings().replace(op_spacing_ms=50)
        self.assertEqual(s.op_spacing_ms, 50)
        with self.assertRaises(ConfigError):
            Settings().replace(op_spacing_ms=0.5)

    def test_load_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"request_timeout_ms": 1000, "pool_max_idle": 1}, fh)
            s = load_settings(path)
            self.assertEqual((s.request_timeout_ms, s.pool_max_idle), (1000, 1))
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("[1, 2]")
            with self.assertRaises(ConfigError):
                load_settings(path)
            with self.assertRaises(ConfigError):
                load_settings(os.path.join(tmp, "missing.json"))
