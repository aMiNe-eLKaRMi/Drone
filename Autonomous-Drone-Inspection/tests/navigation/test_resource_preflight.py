"""Phase 10: a sortie is refused before startup when resources are short."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/navigation'))
import resource_preflight as rp

LIMITS = dict(mem_mb=10500, run_disk_gb=10, host_disk_gb=15, gpu_mb=2000)
OK = dict(mem_available_mb=11000, run_disk_free_gb=800., host_disk_free_gb=90., gpu_free_mb=6000, training_running=False)


def test_enough_resources_start():
    assert rp.evaluate(OK, LIMITS) == []


def test_each_shortage_refuses_with_its_cause():
    cases = {'mem_available_mb': (7000, 'mémoire'), 'run_disk_free_gb': (3., 'disque des runs'),
             'host_disk_free_gb': (5., 'Windows'), 'gpu_free_mb': (500, 'GPU'), 'training_running': (True, 'entraînement')}
    for key, (value, word) in cases.items():
        refusals = rp.evaluate(dict(OK, **{key: value}), LIMITS)
        assert len(refusals) == 1 and word in refusals[0], key


def test_unknown_gpu_or_host_disk_is_not_a_refusal():
    assert rp.evaluate(dict(OK, gpu_free_mb=None, host_disk_free_gb=None), LIMITS) == []


def test_mem_available_is_read_from_meminfo(tmp_path):
    (tmp_path/'meminfo').write_text('MemTotal: 16000000 kB\nMemAvailable:    8192000 kB\n')
    assert rp.mem_available_mb(tmp_path/'meminfo') == 8000


def test_launchers_call_the_preflight_before_startup():
    script = (ROOT/'scripts/run_full_inspection.sh').read_text()
    assert script.index('resource_preflight.py') < script.index('--profile sim')   # before the simulator starts
    assert 'resource_preflight.py' in (ROOT/'scripts/navigation/saada_sorties.py').read_text()
    assert 'yolo_weights_path' not in script and 'check_gpu_runtime' not in script  # no onboard model since 4 Dec. 2026


def test_default_memory_threshold_covers_a_measured_sortie(monkeypatch, capsys):
    """10232 MB at start went down to 3613 MB (guard 3500): a start at 7000 MB must be refused."""
    monkeypatch.setattr(rp, 'mem_available_mb', lambda: 7000)
    monkeypatch.setattr(rp, 'gpu_free_mb', lambda: None)
    monkeypatch.setattr(rp, 'training_running', lambda: False)
    monkeypatch.delenv('RESOURCE_MIN_MEM_MB', raising=False)
    assert rp.main('.') == 2 and 'mémoire disponible 7000' in capsys.readouterr().out
