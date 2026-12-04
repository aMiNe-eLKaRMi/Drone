import importlib.util
from pathlib import Path
import tempfile
import unittest


MODULE_PATH = Path(__file__).resolve().parents[2] / 'scripts/simulation/prepare_px4_startup.py'
SPEC = importlib.util.spec_from_file_location('prepare_px4_startup', MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PreparePx4StartupTests(unittest.TestCase):
    def test_scales_px4_failsafe_timeouts_without_missing_bc_binary(self):
        source = '''# Adapt timeout parameters if simulation runs faster or slower than realtime.
if [ -n "$PX4_SIM_SPEED_FACTOR" ]; then
	COM_DL_LOSS_T_LONGER=$(echo "$PX4_SIM_SPEED_FACTOR * 10" | bc)
	param set COM_DL_LOSS_T $COM_DL_LOSS_T_LONGER
	COM_RC_LOSS_T_LONGER=$(echo "$PX4_SIM_SPEED_FACTOR * 0.5" | bc)
	param set COM_RC_LOSS_T $COM_RC_LOSS_T_LONGER
	COM_OF_LOSS_T_LONGER=$(echo "$PX4_SIM_SPEED_FACTOR * 0.5" | bc)
	param set COM_OF_LOSS_T $COM_OF_LOSS_T_LONGER
	COM_OBC_LOSS_T_LONGER=$(echo "$PX4_SIM_SPEED_FACTOR * 5.0" | bc)
	param set COM_OBC_LOSS_T $COM_OBC_LOSS_T_LONGER
fi
	battery_simulator start
	ekf2 start &
'''
        with tempfile.TemporaryDirectory() as temp:
            src, out = Path(temp) / 'rcS', Path(temp) / 'run-rcS'
            src.write_text(source)
            MODULE.prepare(src, out, sim_bat_drain_s=1200, sim_bat_min_pct=0)
            result = out.read_text()
        self.assertNotIn('| bc', result)
        self.assertIn('python3 -c', result)
        self.assertIn('param set COM_OF_LOSS_T "$COM_OF_LOSS_T_LONGER"', result)
        self.assertLess(result.index('param set SIM_BAT_MIN_PCT'), result.index('battery_simulator start'))

    def test_battery_parameters_are_run_local_and_set_before_module_start(self):
        source = ('#!/bin/sh\n\tparam set DEFAULT 1\n\tbattery_simulator start\n'
                  '\tekf2 start &\n')
        with tempfile.TemporaryDirectory() as temp:
            src, out = Path(temp) / 'rcS', Path(temp) / 'run-rcS'
            src.write_text(source)
            MODULE.prepare(src, out, sim_bat_drain_s=1200, sim_bat_min_pct=0)
            result = out.read_text()
        self.assertIn('param set SIM_BAT_DRAIN 1200', result)
        self.assertIn('param set SIM_BAT_MIN_PCT 0', result)
        self.assertLess(result.index('param set SIM_BAT_DRAIN'), result.index('battery_simulator start'))
        self.assertIn('\tekf2 start &', result)

    def test_height_reference_and_battery_settings_can_coexist(self):
        source = '\tbattery_simulator start\n\tekf2 start &\n'
        with tempfile.TemporaryDirectory() as temp:
            src, out = Path(temp) / 'rcS', Path(temp) / 'run-rcS'
            src.write_text(source)
            MODULE.prepare(src, out, height_reference=0, sim_bat_drain_s=1200,
                           sim_bat_min_pct=0)
            result = out.read_text()
        self.assertLess(result.index('SIM_BAT_MIN_PCT'), result.index('battery_simulator start'))
        self.assertLess(result.index('EKF2_HGT_REF'), result.index('ekf2 start &'))

    def test_invalid_battery_values_fail_closed(self):
        source = '\tbattery_simulator start\n\tekf2 start &\n'
        with tempfile.TemporaryDirectory() as temp:
            src, out = Path(temp) / 'rcS', Path(temp) / 'run-rcS'
            src.write_text(source)
            for kwargs in ({'sim_bat_drain_s': 0}, {'sim_bat_min_pct': 100}):
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    MODULE.prepare(src, out, **kwargs)


if __name__ == '__main__':
    unittest.main()
