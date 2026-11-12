"""Height datum is set before EKF start, without mutating the original rcS."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/simulation'))
from prepare_px4_startup import prepare


def test_reference_is_applied_only_to_run_copy_before_estimator_start(tmp_path):
    source=tmp_path/'rcS';output=tmp_path/'run_rcS'
    original='param set SYS_AUTOSTART 4002\n\tekf2 start &\nmc_pos_control start\n'
    source.write_text(original)
    prepare(source,output,0)
    assert source.read_text()==original
    assert output.read_text().index('param set EKF2_HGT_REF 0')<output.read_text().index('ekf2 start &')
    assert output.read_text().endswith('mc_pos_control start\n')


def test_changed_firmware_layout_fails_closed(tmp_path):
    source=tmp_path/'rcS';source.write_text('ekf2 start\n')
    with pytest.raises(ValueError,match='marker'):
        prepare(source,tmp_path/'run_rcS',0)


def test_barometer_confidence_is_applied_before_ekf_start_and_only_for_baro_reference(tmp_path):
    source=tmp_path/'rcS';output=tmp_path/'run_rcS'
    source.write_text('param set SYS_AUTOSTART 4002\n\tekf2 start &\n')
    prepare(source,output,0,.5)
    text=output.read_text()
    assert text.index('param set EKF2_HGT_REF 0') < text.index('param set EKF2_BARO_NOISE 0.5') < text.index('ekf2 start &')
    with pytest.raises(ValueError,match='barometric reference'):
        prepare(source,output,1,.5)
    with pytest.raises(ValueError,match=r'\[0.01, 15\]'):
        prepare(source,output,0,0.)
