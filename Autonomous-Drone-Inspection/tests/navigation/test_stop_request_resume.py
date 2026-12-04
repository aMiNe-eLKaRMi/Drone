import json
import ast
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from appdrone_executor import archive_stop_request_for_resume


def test_explicit_resume_archives_matching_stop_request(tmp_path):
    mission_id='a27951ab-36f8-435e-aef7-e0111834036b'
    marker=tmp_path/'stop.request'
    payload={'mission_id':mission_id,'requested_at':123.5,'requested_by':'AppDrone'}
    marker.write_text(json.dumps(payload)+'\n')

    archived=archive_stop_request_for_resume(tmp_path,mission_id)

    assert archived['requested_at']==123.5
    assert not marker.exists()
    archive_path=Path(archived['archived_path'])
    assert archive_path.is_file()
    assert json.loads(archive_path.read_text())==payload


def test_explicit_resume_does_not_consume_another_missions_stop(tmp_path):
    marker=tmp_path/'stop.request'
    payload={'mission_id':'other-mission','requested_at':123.5}
    marker.write_text(json.dumps(payload)+'\n')

    try:
        archive_stop_request_for_resume(tmp_path,'requested-mission')
    except RuntimeError as exc:
        assert str(exc)=='existing stop.request belongs to another mission'
    else:
        raise AssertionError('mismatched stop request was accepted')
    assert marker.is_file()


def test_explicit_resume_is_idempotent_when_no_stop_request_remains(tmp_path):
    assert archive_stop_request_for_resume(tmp_path,'mission') is None


def test_outside_home_recovery_consumes_old_stop_before_scheduling_resume():
    tree=ast.parse((ROOT/'scripts/appdrone_executor.py').read_text())
    handler=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='Handler')
    do_post=next(node for node in handler.body if isinstance(node,ast.FunctionDef) and node.name=='do_POST')
    branch=next(node for node in ast.walk(do_post) if isinstance(node,ast.If) and
                isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Attribute) and
                node.test.left.attr=='path' and any(isinstance(value,ast.Constant) and
                value.value=='/recovery/outside-h/restart' for value in node.test.comparators))
    calls=[(node.lineno,node.func.id) for node in ast.walk(branch)
           if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)]
    archived=min(line for line,name in calls if name=='archive_stop_request_for_resume')
    scheduled=min(line for line,name in calls if name=='schedule_queue')
    assert archived < scheduled
    assert 'consumed_stop' in {node.id for node in ast.walk(branch) if isinstance(node,ast.Name)}
