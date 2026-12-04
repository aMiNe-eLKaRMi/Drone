import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "scripts/run_full_inspection.sh"


class LauncherProbeErrexitTest(unittest.TestCase):
    def test_nonzero_docker_probe_is_captured_under_errexit(self):
        source = LAUNCHER.read_text()
        self.assertIn("if probe_output=$(docker exec uas_sim sh -lc", source)
        self.assertIn("probe_rc=$?", source)
        with tempfile.TemporaryDirectory() as tmp:
            fake_docker = pathlib.Path(tmp) / "docker"
            fake_docker.write_text(
                "#!/bin/sh\n"
                "case \"$PROBE_RESULT\" in\n"
                "  absent) echo absent >&2; exit 42;;\n"
                "  transport) echo 'daemon temporarily unavailable' >&2; exit 125;;\n"
                "  *) exit 0;;\n"
                "esac\n"
            )
            fake_docker.chmod(0o755)
            snippet = r'''set -euo pipefail
if probe_output=$(docker exec uas_sim sh -lc 'kill -0 "$1" 2>/dev/null || exit 42' sh 123 2>&1); then
  probe_rc=0
else
  probe_rc=$?
fi
printf 'rc=%s output=%s\n' "$probe_rc" "$probe_output"
'''
            for result, expected in (
                ("absent", "rc=42 output=absent"),
                ("transport", "rc=125 output=daemon temporarily unavailable"),
                ("ok", "rc=0 output="),
            ):
                completed = subprocess.run(
                    ["bash", "-c", snippet],
                    env={"PATH": f"{tmp}:{__import__('os').environ['PATH']}", "PROBE_RESULT": result},
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIn(expected, completed.stdout)


if __name__ == "__main__":
    unittest.main()
