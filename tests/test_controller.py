import importlib.util
import pathlib
import sys
import unittest

spec = importlib.util.spec_from_file_location(
    "controller",
    pathlib.Path(__file__).parent.parent / "custom_components/solar_control/controller.py",
)
c = importlib.util.module_from_spec(spec)
sys.modules["controller"] = c
spec.loader.exec_module(c)


def cfg(**kw):
    base = dict(start_delay=60, stop_delay=120)
    base.update(kw)
    return c.Config(**base)


def run(ctl, now, avail, mode=c.SMART, connected=True, allowed=True):
    return ctl.decide(now, mode, connected, allowed, avail)


class ControllerTest(unittest.TestCase):
    def test_off_and_disconnected(self):
        ctl = c.Controller(cfg())
        self.assertFalse(run(ctl, 0, 9000, c.OFF).on)
        self.assertFalse(run(ctl, 0, 9000, connected=False).on)

    def test_fast_is_max_current(self):
        d = run(c.Controller(cfg()), 0, 0, c.FAST)
        self.assertEqual((d.on, d.current), (True, 16))
        self.assertEqual(d.power, 16 * 230 * 3)

    def test_smart_waits_for_start_delay(self):
        ctl = c.Controller(cfg())  # min power 4140 W
        self.assertFalse(run(ctl, 0, 4900).on)
        self.assertFalse(run(ctl, 59, 4900).on)
        d = run(ctl, 60, 4900)
        self.assertTrue(d.on)
        self.assertEqual(d.current, 7)

    def test_surplus_dip_resets_start_timer(self):
        ctl = c.Controller(cfg())
        run(ctl, 0, 4900)
        run(ctl, 30, 0)
        self.assertFalse(run(ctl, 70, 4900).on)

    def test_stop_only_after_delay_runs_at_min_meanwhile(self):
        ctl = c.Controller(cfg(start_delay=0))
        self.assertTrue(run(ctl, 0, 4900).on)
        d = run(ctl, 10, 3500)
        self.assertEqual((d.on, d.current), (True, 6))
        self.assertTrue(run(ctl, 100, 3500).on)
        self.assertFalse(run(ctl, 131, 3500).on)

    def test_current_capped_at_max(self):
        ctl = c.Controller(cfg(start_delay=0))
        run(ctl, 0, 20000)
        self.assertEqual(run(ctl, 10, 20000).current, 16)

    def test_missing_input_is_safe(self):
        ctl = c.Controller(cfg(start_delay=0))
        self.assertFalse(run(ctl, 0, None).on)
        run(ctl, 0, 4900)
        d = run(ctl, 10, None)
        self.assertEqual((d.on, d.current), (True, 6))

    def test_switch_uses_rated_power(self):
        ctl = c.Controller(cfg(kind="switch", rated_power=2000, start_delay=0))
        self.assertFalse(run(ctl, 0, 1500).on)
        d = run(ctl, 1, 2200)
        self.assertEqual((d.on, d.power), (True, 2000))
        self.assertFalse(c.Controller(cfg(kind="switch", rated_power=2000)).safe_state().on)

    def test_min_on_time_blocks_stop(self):
        ctl = c.Controller(cfg(kind="switch", rated_power=2000, start_delay=0, stop_delay=0, min_on=600))
        self.assertTrue(run(ctl, 0, 2500).on)
        self.assertTrue(run(ctl, 100, 0).on)       # wants to stop, compressor protected
        self.assertFalse(run(ctl, 700, 0).on)

    def test_min_off_time_blocks_restart(self):
        ctl = c.Controller(cfg(kind="switch", rated_power=2000, start_delay=0, stop_delay=0, min_off=300))
        run(ctl, 0, 2500)
        run(ctl, 10, 0)
        self.assertFalse(run(ctl, 100, 2500).on)
        self.assertTrue(run(ctl, 400, 2500).on)

    def test_manual_off_ignores_min_on(self):
        ctl = c.Controller(cfg(kind="switch", rated_power=2000, start_delay=0, min_on=600))
        run(ctl, 0, 2500)
        self.assertFalse(run(ctl, 5, 2500, c.OFF).on)

    def test_blocked_by_condition(self):
        ctl = c.Controller(cfg(kind="switch", rated_power=2000, start_delay=0, stop_delay=0))
        d = run(ctl, 0, 5000, allowed=False)
        self.assertEqual((d.on, d.reason), (False, "blocked by condition"))
        run(ctl, 1, 5000)
        self.assertFalse(run(ctl, 2, 5000, allowed=False).on)


if __name__ == "__main__":
    unittest.main()
