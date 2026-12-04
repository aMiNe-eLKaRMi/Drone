"""An explicit startup cwd must not make the run's flight log disappear."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/analysis'))
from archive_px4_log import archive


@pytest.mark.parametrize('folder',['rootfs/log','log'])
def test_exact_log_name_is_archived_from_either_supported_startup_cwd(tmp_path,folder):
    run=tmp_path/'run';run.mkdir()
    (run/'px4_gz.log').write_text('Opened full log file: ./log/2026-11-08/18_24_11.ulg\n')
    log=tmp_path/'build'/folder/'2026-11-08/18_24_11.ulg';log.parent.mkdir(parents=True);log.write_bytes(b'ulog evidence')
    records=archive(run,tmp_path/'build')
    assert (run/'px4/18_24_11.ulg').read_bytes()==b'ulog evidence'
    assert records[0]['source']==str(log)


def test_missing_named_log_never_selects_newest_historical_log(tmp_path):
    run=tmp_path/'run';run.mkdir();(run/'px4_gz.log').write_text('./log/2026-11-08/18_24_11.ulg')
    historical=tmp_path/'build/log/2026-11-08/18_24_12.ulg';historical.parent.mkdir(parents=True);historical.write_bytes(b'other flight')
    with pytest.raises(ValueError,match='exact run ULog'):
        archive(run,tmp_path/'build')
