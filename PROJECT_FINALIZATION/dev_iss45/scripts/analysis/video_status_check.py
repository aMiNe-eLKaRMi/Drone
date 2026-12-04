#!/usr/bin/env python3
"""Final, truthful video state of a run after the recorders stopped.

The recorder writes ``analysis/video_status.json`` itself. This check runs
on the host after shutdown: if the recorder never reached a terminal state
(killed, never started, still finalizing) the status becomes ``failed`` with
the cause, and an ``available`` status is re-verified against the file.
"""
import json
from pathlib import Path
import subprocess
import sys
import time


def reverify(run, video):
    """Decode a file left by a recorder whose status write failed."""
    out = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                          '-show_entries', 'stream=nb_read_frames:format=duration', '-of', 'json', str(video)],
                         capture_output=True, text=True, timeout=300)
    if out.returncode:
        return None
    data = json.loads(out.stdout)
    frames = int((data.get('streams') or [{}])[0].get('nb_read_frames') or 0)
    duration = float((data.get('format') or {}).get('duration') or 0.)
    return (frames, duration) if frames > 0 and duration > 0 else None


def check(run, reverify_failed=False):
    path = Path(run)/'analysis/video_status.json'
    try:
        status = json.loads(path.read_text())
    except (OSError, ValueError):
        status = {'state': 'missing'}
    state = status.get('state')
    video = Path(run)/'analysis/flight_video.mp4'
    if reverify_failed and state == 'failed' and video.is_file():
        probed = reverify(run, video)
        if probed:
            status = dict(state='available', path=video.name, frames=probed[0], duration_s=round(probed[1], 2),
                          size_bytes=video.stat().st_size, corrected_from=status,
                          note='statut réécrit après décodage ffprobe complet du fichier')
            state = 'available'
    if state == 'available':
        video = Path(run)/'analysis'/status.get('path', 'flight_video.mp4')
        probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(video)],
                               capture_output=True, text=True, timeout=60) if video.is_file() else None
        if probe is None or probe.returncode:
            status = dict(state='failed', reason='fichier vidéo annoncé mais absent ou illisible', previous=status)
    elif state != 'failed':
        reasons = {'missing': 'enregistreur vidéo non démarré (aucun statut)',
                   'starting': 'enregistreur vidéo non démarré ou arrêté avant la première image',
                   'recording': 'enregistreur vidéo interrompu avant la finalisation',
                   'finalizing': 'finalisation vidéo non terminée dans le délai'}
        partial = Path(run)/'analysis/flight_video.part.mp4'
        status = dict(state='failed', reason=reasons.get(state, f'état vidéo inattendu : {state}'),
                      partial=partial.name if partial.exists() else None, previous=status)
    status['checked_at'] = time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status, indent=2)+'\n')
    print(json.dumps({k: status.get(k) for k in ('state', 'reason', 'frames', 'duration_s')}))
    return status


if __name__ == '__main__':
    check(sys.argv[1], reverify_failed='--reverify-failed' in sys.argv[2:])
