"""A-16: an attachment whose file was lost keeps its record but is flagged, so
the interface shows « fichier indisponible » instead of requesting it."""
from app.config import settings
from app.models import Attachment
from app.presentation import attachment_data


def test_lost_file_is_flagged_and_nothing_is_recreated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_path", tmp_path)
    (tmp_path / "present.jpg").write_bytes(b"x")
    present = Attachment(id=1, storage_key="present.jpg", filename="a.jpg", content_type="image/jpeg", size=1)
    lost = Attachment(id=2, storage_key="lost.jpg", filename="b.jpg", content_type="image/jpeg", size=1)
    odd = Attachment(id=3, storage_key="../present.jpg", filename="c.jpg", content_type="image/jpeg", size=1)
    assert attachment_data(present)["file_available"] is True
    assert attachment_data(lost)["file_available"] is False
    assert attachment_data(odd)["file_available"] is False
    assert not (tmp_path / "lost.jpg").exists()
