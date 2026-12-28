from pathlib import Path
import tempfile
import unittest

from voltpulse.power import ConnectionDebouncer, PowerState, is_power_event, read_power


class PowerSupplyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def node(self, name, **attributes):
        node = self.root / name
        node.mkdir(exist_ok=True)
        for field, value in attributes.items():
            (node / field).write_text(str(value))

    def test_threshold_and_aggregation_with_duplicate_adapter(self):
        self.node("BAT0", type="Battery", status="Not charging", capacity=96, power_now=0)
        self.node("AC", type="Mains", online=1, power_now=15_000_000)
        self.node("ucsi-source-psy-1", type="USB", online=0, voltage_now=20_000_000, current_now=4_000_000)
        self.node("ucsi-source-psy-2", type="USB", online=1, voltage_now=5_000_000, current_now=3_000_000)
        self.assertEqual(read_power(self.root), PowerState(True, 96, 15.0, False))
        self.node("AC", online=0)
        self.assertTrue(read_power(self.root).connected)
        self.node("ucsi-source-psy-2", online=0)
        self.assertEqual(read_power(self.root), PowerState(False, 96, None, False))

    def test_battery_telemetry_priority_and_computed_power(self):
        self.node("AC", type="Mains", online=1, voltage_now=20_000_000, current_now=-4_000_000)
        self.node("BAT0", type="Battery", status="Charging", capacity=38, power_now=65_000_000)
        self.assertEqual(read_power(self.root), PowerState(True, 38, 65.0, True))
        self.node("BAT0", power_now="missing")
        self.assertEqual(read_power(self.root).watts, 80.0)
        self.node("AC", current_now=0)
        self.node("BAT0", voltage_now=12_000_000, current_now=2_000_000)
        self.assertEqual(read_power(self.root).watts, 24.0)

    def test_charging_fallback_and_desktop_without_battery(self):
        self.node("phone", type="USB", scope="Device", online=1)
        self.assertEqual(read_power(self.root), PowerState())
        self.node("BAT0", type="Battery", status="Charging", capacity=12)
        self.assertEqual(read_power(self.root), PowerState(True, 12, None, True))
        self.node("BAT0", present=0)
        self.node("UPS", type="UPS", online=1)
        self.assertEqual(read_power(self.root), PowerState(True, None, None, False))

    def test_readable_unplug_overrides_stale_battery_status(self):
        self.node("AC", type="Mains", online=0)
        self.node("BAT0", type="Battery", status="Charging", capacity=62)
        self.assertEqual(read_power(self.root), PowerState(False, 62, None, False))

    def test_uevent_filter(self):
        self.assertTrue(is_power_event(b"change@/devices/AC\0SUBSYSTEM=power_supply\0SEQNUM=12\0"))
        self.assertFalse(is_power_event(b"SUBSYSTEM=power_supply_extra\0"))


class DebounceTests(unittest.TestCase):
    def test_brief_pd_handshake_does_not_trigger(self):
        debounce = ConnectionDebouncer(False)
        self.assertIsNone(debounce.update(True, 10.0))
        self.assertIsNone(debounce.update(False, 10.1))
        self.assertIsNone(debounce.update(True, 10.2))
        self.assertIsNone(debounce.update(True, 10.49))
        self.assertIs(debounce.update(True, 10.51), True)
        self.assertIsNone(debounce.update(True, 11.0))
        self.assertIs(debounce.update(False, 11.01), False)

    def test_starting_on_ac_does_not_trigger(self):
        debounce = ConnectionDebouncer(True)
        self.assertIsNone(debounce.update(True, 1))
        self.assertIs(debounce.update(False, 1.01), False)
