import hashlib

import httpx
import pytest

from bridge import send_photos as bridge


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "a.jpg"
    path.write_bytes(b"content")
    return path


def client(answers):
    """Client whose successive answers are HTTP codes or exceptions."""
    remaining = iter(answers)

    def handler(request):
        answer = next(remaining)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer, json={"detections": []})

    return httpx.Client(
        transport=httpx.MockTransport(handler), base_url="https://example.test"
    )


def test_encryption_is_required_on_the_network():
    assert bridge.check_url("https://a.test/") == "https://wrong.test"
    assert bridge.check_url("http://127.0.0.1:8010") == "http://127.0.0.1:8010"
    for url in ("http://a.test", "ftp://127.0.0.1", "http://localhost.a.test"):
        with pytest.raises(ValueError):
            bridge.check_url(url)


def test_temporary_failures_are_retried(photo):
    answers = [503, httpx.ConnectError("down"), 429, 200]
    result = bridge.send(client(answers), photo, 0)
    assert result["sha256"] == hashlib.sha256(b"content").hexdigest()
    assert result["detections"] == []


def test_permanent_refusal_is_not_retried(photo):
    with pytest.raises(httpx.HTTPStatusError):
        bridge.send(client([401]), photo, 0)


def test_gives_up_after_four_attempts(photo):
    with pytest.raises(httpx.HTTPStatusError):
        bridge.send(client([503] * 4), photo, 0)
    with pytest.raises(httpx.ConnectError):
        bridge.send(client([httpx.ConnectError("down")] * 4), photo, 0)


def test_command(photo, tmp_path, monkeypatch):
    frames = tmp_path / "run/inspection_frames"
    frames.mkdir(parents=True)
    photo.rename(frames / "a.jpg")
    body = {"detections": [], "model_version": "1"}
    monkeypatch.setattr(bridge, "send", lambda *args: body)
    monkeypatch.setenv("INFERENCE_API_KEY", "k")
    out = tmp_path / "out.json"
    arguments = [str(tmp_path / "run"), "--url", "https://a.test", "--out", str(out)]
    monkeypatch.setattr("sys.argv", ["send_photos", *arguments])
    bridge.main()
    assert '"photos": 1' in out.read_text()
