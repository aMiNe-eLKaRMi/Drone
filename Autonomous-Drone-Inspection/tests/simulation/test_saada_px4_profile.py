import os
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / 'scripts/simulation/saada_px4_profile.sh'
PREPARE_PATH = ROOT / 'scripts/simulation/prepare_px4_startup.py'
# Real PX4 SITL startup script inside the uas_sim container (used when present).
REAL_RCS = Path('/home/uas/PX4-Autopilot/build/px4_sitl_default/rootfs/etc/init.d-posix/rcS')
SPEC = importlib.util.spec_from_file_location('prepare_px4_startup', PREPARE_PATH)
PREPARE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREPARE)


class SaadaPx4ProfileTest(unittest.TestCase):
    def test_defaults_to_gazebo_gps_height_reference(self):
        result = subprocess.run(
            ['bash', '-c', 'source "$1"; configure_saada_px4_profile; printf "%s" "$SAADA_HEIGHT_REFERENCE"',
             'test', str(PROFILE)],
            check=True, capture_output=True, text=True,
            env={k: v for k, v in os.environ.items() if k != 'SAADA_HEIGHT_REFERENCE'},
        )
        self.assertEqual(result.stdout, 'gps')

    def test_explicit_comparison_modes_are_preserved(self):
        for reference in ('firmware_default', 'barometric', 'gps'):
            with self.subTest(reference=reference):
                result = subprocess.run(
                    ['bash', '-c', 'source "$1"; configure_saada_px4_profile; printf "%s" "$SAADA_HEIGHT_REFERENCE"',
                     'test', str(PROFILE)],
                    check=True, capture_output=True, text=True,
                    env={**os.environ, 'SAADA_HEIGHT_REFERENCE': reference},
                )
                self.assertEqual(result.stdout, reference)

    def startup_for(self, reference):
        """Startup script produced by the launcher's own argument function."""
        args = subprocess.run(
            ['bash', '-c', 'source "$1"; configure_saada_px4_profile; saada_px4_startup_args', 'test', str(PROFILE)],
            check=True, capture_output=True, text=True,
            env={**{k: v for k, v in os.environ.items() if not k.startswith('SAADA_')}, 'SAADA_HEIGHT_REFERENCE': reference},
        ).stdout.split()
        options = dict(zip(args[::2], args[1::2]))
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'run-rcS'
            source = REAL_RCS if REAL_RCS.is_file() else Path(temp) / 'rcS'
            if source != REAL_RCS:
                source.write_text('\tbattery_simulator start\n\tekf2 start &\n')
            height = options.get('--height-reference')
            PREPARE.prepare(source, output, height_reference=None if height is None else int(height),
                            sim_bat_drain_s=float(options['--sim-bat-drain-s']),
                            sim_bat_min_pct=float(options['--sim-bat-min-pct']))
            return output.read_text()

    def test_firmware_default_leaves_height_reference_and_overrides_precede_ekf(self):
        # Formerly read from run full_inspection_20261127_115752_40751, deleted
        # on 29 Nov. The same property is now produced by the launcher's code.
        self.assertNotIn('EKF2_HGT_REF', self.startup_for('firmware_default'))
        for reference, value in (('gps', 1), ('barometric', 0)):
            configured = self.startup_for(reference)
            self.assertLess(configured.index(f'param set EKF2_HGT_REF {value}'), configured.index('ekf2 start &'))
        self.assertIn('SIM_BAT_DRAIN 1200', self.startup_for('gps'))

class ExternalVisionStartupTest(unittest.TestCase):
    """Phase 3: EV fusion parameters only for profile 3, never yaw."""

    def _rcs(self):
        folder = Path(tempfile.mkdtemp())
        source = folder / 'rcS'
        source.write_text('\tbattery_simulator start\n\tekf2 start &\n')
        return source, folder / 'out'

    def test_ev_parameters_are_set_before_ekf2_starts(self):
        source, out = self._rcs()
        PREPARE.prepare(source, out, external_vision=(7, 60., 1, .15, .15))
        text = out.read_text()
        self.assertIn('param set EKF2_EV_CTRL 7', text)
        self.assertLess(text.index('EKF2_EV_CTRL'), text.index('ekf2 start'))

    def test_yaw_fusion_is_refused(self):
        source, out = self._rcs()
        with self.assertRaises(ValueError):
            PREPARE.prepare(source, out, external_vision=(15, 60., 1, .15, .15))

    def test_profile_args_add_ev_only_with_visual_odometry(self):
        def args(vo):
            env = {**os.environ, 'VISUAL_ODOMETRY': vo}
            env.pop('SAADA_HEIGHT_REFERENCE', None)
            return subprocess.run(['bash', '-c', 'source "$1"; configure_saada_px4_profile; saada_px4_startup_args',
                                   'test', str(PROFILE)], check=True, capture_output=True, text=True, env=env).stdout
        self.assertNotIn('--ev-ctrl', args('false'))
        self.assertIn('--ev-ctrl\n4', args('true'))


if __name__ == '__main__':
    unittest.main()
