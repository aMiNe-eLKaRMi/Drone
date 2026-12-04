"""Flight video finalization and truthful status (no ROS needed)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/analysis'))
import flight_video_recorder as recorder
import video_status_check


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg required')
class FlightVideo(unittest.TestCase):
    def make_part(self, folder, frames=12):
        part = folder/'flight_video.part.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'testsrc=size=640x360:rate=4:duration={frames/4}',
                        '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
                        '-movflags', '+frag_keyframe+empty_moov+default_base_moof', str(part)], check=True)
        return part

    def test_finalize_produces_a_checked_playable_file(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp); (run/'analysis').mkdir()
            part = self.make_part(run/'analysis')
            status = run/'analysis/video_status.json'
            self.assertEqual(recorder.finalize(part, run/'analysis/flight_video.mp4', status, 12, 0.), 0)
            data = json.loads(status.read_text())
            self.assertEqual((data['state'], data['path'], data['frames']), ('available', 'flight_video.mp4', 12))
            self.assertGreater(data['duration_s'], 2)
            self.assertFalse(part.exists())
            self.assertEqual(video_status_check.check(run)['state'], 'available')

    def test_no_frames_is_a_failure_with_cause(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp); (run/'analysis').mkdir()
            status = run/'analysis/video_status.json'
            self.assertEqual(recorder.finalize(run/'analysis/none.part.mp4', run/'analysis/flight_video.mp4', status, 0, 0.), 1)
            self.assertIn('aucune image', json.loads(status.read_text())['reason'])

    def test_interrupted_or_missing_recorder_is_never_available(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp); (run/'analysis').mkdir()
            self.assertEqual(video_status_check.check(run)['state'], 'failed')
            (run/'analysis/video_status.json').write_text(json.dumps({'state': 'recording'}))
            self.assertIn('interrompu', video_status_check.check(run)['reason'])
            (run/'analysis/video_status.json').write_text(json.dumps({'state': 'available', 'path': 'flight_video.mp4'}))
            self.assertIn('absent', video_status_check.check(run)['reason'])


if __name__ == '__main__':
    unittest.main()
