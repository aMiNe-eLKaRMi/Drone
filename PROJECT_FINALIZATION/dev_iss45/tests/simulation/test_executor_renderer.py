import importlib.util, pathlib, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("appdrone_executor_renderer", ROOT / "scripts/appdrone_executor.py")
module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)


def test_renderer_defaults_to_gpu_and_accepts_software():
    assert module.gz_renderer({}) == "gpu"
    assert module.gz_renderer({"APPDRONE_GZ_RENDERER": "software"}) == "software"
    assert module.gz_renderer({"APPDRONE_GZ_RENDERER": " GPU "}) == "gpu"


def test_renderer_rejects_unknown_value():
    with pytest.raises(ValueError):
        module.gz_renderer({"APPDRONE_GZ_RENDERER": "auto"})


def test_navigation_profile_is_stable_unless_explicitly_experimental():
    assert module.navigation_profile({}) == "stable"
    assert module.navigation_profile({"APPDRONE_NAVIGATION_PROFILE": "sensors_experimental"}) == "sensors_experimental"
    with pytest.raises(ValueError):
        module.navigation_profile({"APPDRONE_NAVIGATION_PROFILE": "ekf"})


def test_experimental_plans_use_the_sensor_profile_margins():
    import json
    sys.path.insert(0, str(ROOT / "scripts/navigation"))
    from make_sensor_profile import build
    stable = json.loads((ROOT / "config/environments/residence_saada.yaml").read_text())
    sensor = build(stable)
    assert sensor["navigation"]["ground_truth_navigation"] is False
    assert sensor["navigation"]["obstacle_clearance"] > stable["navigation"]["obstacle_clearance"]
    assert sensor["experimental"]["profile"] == "sensor_navigation"
