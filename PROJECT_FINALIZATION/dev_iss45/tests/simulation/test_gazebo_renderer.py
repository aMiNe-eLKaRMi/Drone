import unittest

from scripts.analysis.check_gazebo_renderer import require_rtx_renderer, require_software_renderer


class GazeboRendererTest(unittest.TestCase):
    def test_accepts_active_rtx_renderer_even_if_egl_lists_software_candidate(self):
        log = """EGL Device: EGL_MESA_device_software #0
GL_RENDERER = D3D12 (NVIDIA GeForce RTX 4060 Laptop GPU)
Device Name: D3D12 (NVIDIA GeForce RTX 4060 Laptop GPU)
"""
        self.assertIn("RTX 4060", require_rtx_renderer(log))

    def test_rejects_llvmpipe(self):
        with self.assertRaisesRegex(RuntimeError, "software"):
            require_rtx_renderer("GL_RENDERER = llvmpipe (LLVM 15.0.7)")

    def test_rejects_missing_active_renderer(self):
        with self.assertRaisesRegex(RuntimeError, "not reported"):
            require_rtx_renderer("EGL Device: EGL_MESA_device_software #0")

    def test_rejects_other_gpu(self):
        with self.assertRaisesRegex(RuntimeError, "does not identify RTX 4060"):
            require_rtx_renderer("GL_RENDERER = Intel(R) UHD Graphics")

    def test_explicit_software_request_requires_llvmpipe(self):
        self.assertIn("llvmpipe", require_software_renderer("GL_RENDERER = llvmpipe (LLVM 15.0.7, 256 bits)"))

    def test_explicit_software_request_rejects_a_gpu(self):
        with self.assertRaisesRegex(RuntimeError, "software rendering was requested"):
            require_software_renderer("GL_RENDERER = D3D12 (NVIDIA GeForce RTX 4060 Laptop GPU)")

    def test_explicit_software_request_rejects_missing_renderer(self):
        with self.assertRaisesRegex(RuntimeError, "not reported"):
            require_software_renderer("EGL Device: EGL_MESA_device_software #0")


if __name__ == "__main__":
    unittest.main()


class LauncherRendererGateTest(unittest.TestCase):
    """Runs the renderer gate of run_full_inspection.sh with a fake `docker`.

    30 Nov 2026: WSL powered off during a mission start; `docker exec` failed
    silently (rc 66) and the launcher reported a renderer mismatch."""

    def _run(self, docker_body):
        import os, re, subprocess, tempfile
        from pathlib import Path
        script = (Path(__file__).resolve().parents[2] / "scripts/run_full_inspection.sh").read_text()
        start = script.index("renderer_mode=gpu;")
        end = script.index("\nfi\n", start) + 4
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp, "docker")
            fake.write_text("#!/bin/bash\n" + docker_body + "\n")
            fake.chmod(0o755)
            block = 'UAS_GZ_RENDERER=software; OUT="%s"\n%s\necho GATE_PASSED\n' % (tmp, script[start:end])
            proc = subprocess.run(["bash", "-c", block], capture_output=True, text=True,
                                  env={**os.environ, "PATH": tmp + ":" + os.environ["PATH"]})
            return proc, Path(tmp, "gazebo_renderer_check.log").read_text()

    def test_silent_docker_failure_is_not_reported_as_a_renderer_mismatch(self):
        proc, log = self._run("exit 66")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Docker/WSL injoignable", proc.stderr)
        self.assertNotIn("rendu demandé", proc.stderr)
        self.assertIn("UNVERIFIED", log)

    def test_real_mismatch_is_still_refused(self):
        proc, _ = self._run('[[ $2 == uas_sim && $3 == python3 ]] && { echo "[GAZEBO_GPU_RENDERER] ERROR: software rendering was requested but Gazebo uses: D3D12" >&2; exit 1; }; exit 0')
        self.assertEqual(proc.returncode, 1)
        self.assertIn("n’utilise pas le rendu demandé (software)", proc.stderr)

    def test_verified_software_renderer_passes(self):
        proc, _ = self._run('echo "[GAZEBO_GPU_RENDERER] ACTIVE (software): llvmpipe"; exit 0')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("GATE_PASSED", proc.stdout)


class Px4WatchdogProbeTest(unittest.TestCase):
    def test_px4_probe_matches_the_process_name_not_its_own_command_line(self):
        # 30 Nov 2026: `pgrep -f "bin/px4 -d"` inside `sh -c '...'` matched the
        # probe itself, so a dead PX4 was never detected (ISS-47).
        import re
        from pathlib import Path
        script = (Path(__file__).resolve().parents[2] / "scripts/run_full_inspection.sh").read_text()
        probe = re.search(r"px4_probe=\$\(docker exec uas_sim sh -c '([^']*)'", script)
        self.assertIsNotNone(probe)
        self.assertIn("pgrep -x px4", probe.group(1))
        self.assertNotIn("-f", probe.group(1))
        mavros = re.search(r"mavros_probe=\$\(docker exec uas_sim sh -c '([^']*)'", script)
        self.assertIsNotNone(mavros)
        self.assertIn("pgrep -x mavros_node", mavros.group(1))
        self.assertNotIn("-f", mavros.group(1))
