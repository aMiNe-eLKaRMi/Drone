import hashlib
import json
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/navigation'))
from campaign_checkpoint import persist_capture


def test_accepted_capture_is_checkpointed_with_stable_key_and_proof(tmp_path):
    run=tmp_path/'full_inspection_test';frames=run/'inspection_frames';frames.mkdir(parents=True)
    image=frames/'initial_0001_1.jpg';image.write_bytes(b'validated-jpeg-fixture')
    key='["B01","F1","E0",0.5]';asset='asset-sha'
    plan={'plan_sha256':'plan-sha','sortie':{'total_keys':[key,'next']}}
    request={'request_id':'initial_0001_1','inspection_context':{'coverage_key':key}}
    sidecar={'accepted':True,'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),
        'inspection_context':{'coverage_key':key,'plan_sha256':'plan-sha','mission_id':'mission-1'}}
    (frames/'initial_0001_1.json').write_text(json.dumps(sidecar))
    checkpoint=tmp_path/'checkpoint.json'
    checkpoint.write_text(json.dumps({'asset_sha256':asset,'completed':[],'observations':[]}))
    proof=persist_capture(checkpoint,run,request,plan,asset)
    saved=json.loads(checkpoint.read_text())
    assert saved['completed']==[key]
    assert saved['total_keys']==[key,'next']
    assert saved['observations'][0]['image_sha256']==proof['image_sha256']
    assert saved['observations'][0]['sidecar']==str(frames/'initial_0001_1.json')
    persist_capture(checkpoint,run,request,plan,asset)
    assert len(json.loads(checkpoint.read_text())['observations'])==1


def test_capture_checkpoint_rejects_unaccepted_or_tampered_evidence(tmp_path):
    run=tmp_path/'run';frames=run/'inspection_frames';frames.mkdir(parents=True)
    image=frames/'initial_1.jpg';image.write_bytes(b'photo')
    key='k';plan={'plan_sha256':'p','sortie':{'total_keys':[key]}}
    request={'request_id':'initial_1','inspection_context':{'coverage_key':key}}
    sidecar={'accepted':True,'image_sha256':'wrong','inspection_context':{'coverage_key':key,'plan_sha256':'p'}}
    (frames/'initial_1.json').write_text(json.dumps(sidecar))
    checkpoint=tmp_path/'checkpoint.json';checkpoint.write_text(json.dumps({'asset_sha256':'a','completed':[]}))
    with pytest.raises(ValueError,match='hash'):
        persist_capture(checkpoint,run,request,plan,'a')
    assert json.loads(checkpoint.read_text())['completed']==[]
