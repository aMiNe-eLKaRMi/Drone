from io import BytesIO
import warnings
from uuid import uuid4
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from sqlalchemy.orm import Session
from .access import accessible, attachment_parent, require_write, accessible_attachment
from .config import settings
from .database import get_db
from .models import Attachment, User, Comment
from .presentation import attachment_data
from .security import current_user
from .services import audit

router = APIRouter(prefix="/attachments", tags=["Fichiers privés"])
PARENT_FIELDS = {
    "apartments": "apartment_id",
    "inspections": "inspection_id",
    "anomalies": "anomaly_id",
    "tickets": "ticket_id",
    "interventions": "intervention_id",
    "reopens": "reopen_id",
}
Image.MAX_IMAGE_PIXELS = 24_000_000


def validate_file(content: bytes):
    if content.startswith(b"%PDF-"):
        try:
            pdf = PdfReader(BytesIO(content), strict=True)
            root = pdf.trailer["/Root"]
            if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 50:
                raise ValueError()
            # Uploaded documents are downloadable only, never embedded as HTML.
            if any(
                name in root for name in ("/OpenAction", "/AA", "/Names", "/AcroForm")
            ):
                raise ValueError()
            for page in pdf.pages:
                if "/AA" in page or "/Annots" in page:
                    raise ValueError()
            return content, "application/pdf", ".pdf"
        except Exception:
            raise HTTPException(
                422, "Le PDF est invalide, protégé, interactif ou dépasse 50 pages."
            )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as img:
                if img.format not in {"JPEG", "PNG", "WEBP"}:
                    raise ValueError()
                img.load()
                img.thumbnail((3200, 3200))
                output = BytesIO()
                # Re-encoding strips EXIF location data and untrusted trailing content.
                img.convert("RGB").save(output, format="JPEG", quality=88)
                return output.getvalue(), "image/jpeg", ".jpg"
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise HTTPException(
            422,
            "Envoyez une image JPEG, PNG ou WebP valide (24 mégapixels maximum), ou un PDF simple.",
        )


@router.post("", status_code=201)
async def upload(
    resource_type: str = Form(...),
    resource_id: int = Form(...),
    phase: str = Form("general"),
    visibility: str = Form("public"),
    comment_id: int | None = Form(None),
    include_in_report: bool = Form(False),
    file: UploadFile = File(...),
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if resource_type not in PARENT_FIELDS or phase not in {
        "general",
        "before",
        "after",
    }:
        raise HTTPException(422, "Type de pièce jointe invalide.")
    obj = accessible(db, resource_type, resource_id, actor)
    require_write(resource_type, obj, actor)
    if visibility not in {"public", "internal"}:
        raise HTTPException(422, "Visibilité invalide.")
    if actor.role == "client" and visibility != "public":
        raise HTTPException(403, "Les pièces internes sont réservées à l’équipe.")
    if comment_id:
        comment = db.get(Comment, comment_id)
        field = PARENT_FIELDS[resource_type]
        if (
            not comment
            or not hasattr(comment, field)
            or getattr(comment, field) != obj.id
        ):
            raise HTTPException(422, "Le commentaire doit appartenir au même dossier.")
        visibility = comment.visibility
        if actor.role == "client" and visibility != "public":
            raise HTTPException(404, "Commentaire introuvable.")
    if visibility == "internal" and include_in_report:
        raise HTTPException(
            422, "Un fichier interne ne peut pas être inclus dans un rapport client."
        )
    if (resource_type == "inspections" and obj.published) or (
        resource_type == "anomalies" and obj.inspection.published
    ):
        raise HTTPException(
            409, "Retirez la publication avant d’ajouter des photos d’inspection."
        )
    if include_in_report and actor.role != "admin":
        raise HTTPException(
            403, "Seul l’administrateur sélectionne les photos des rapports."
        )
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if not content or len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            413, f"Le fichier doit faire entre 1 octet et {settings.max_upload_mb} Mo."
        )
    content, content_type, extension = validate_file(content)
    filename = (file.filename or "document").replace("\\", "/").split("/")[-1][:180]
    storage_key = uuid4().hex + extension
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    path = settings.storage_path / storage_key
    path.write_bytes(content)
    attachment = Attachment(
        **{PARENT_FIELDS[resource_type]: obj.id},
        uploader_id=actor.id,
        filename=filename,
        storage_key=storage_key,
        content_type=content_type,
        size=len(content),
        phase=phase,
        visibility=visibility,
        comment_id=comment_id,
        include_in_report=include_in_report,
    )
    try:
        db.add(attachment)
        db.flush()
        audit(db, actor, "Pièce jointe ajoutée", resource_type, obj.id, filename)
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return attachment_data(attachment)


@router.get("/{record_id}")
def download(
    record_id: int, actor: User = Depends(current_user), db: Session = Depends(get_db)
):
    attachment = db.get(Attachment, record_id)
    if not attachment:
        raise HTTPException(404, "Pièce jointe introuvable.")
    accessible_attachment(db, attachment, actor)
    path = settings.storage_path / attachment.storage_key
    if not path.is_file():
        raise HTTPException(404, "Le fichier est indisponible.")
    return FileResponse(
        path,
        media_type=attachment.content_type,
        filename=attachment.filename,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.patch("/{record_id}/report-selection")
def select_for_report(
    record_id: int,
    selected: bool,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if actor.role != "admin":
        raise HTTPException(403, "Cette action est réservée à l’administrateur.")
    attachment = db.get(Attachment, record_id)
    if not attachment:
        raise HTTPException(404, "Pièce jointe introuvable.")
    kind, parent_id = attachment_parent(attachment)
    obj = accessible(db, kind, parent_id, actor)
    if (kind == "inspections" and obj.published) or (
        kind == "anomalies" and obj.inspection.published
    ):
        raise HTTPException(
            409, "Retirez la publication avant de modifier les photos du rapport."
        )
    if attachment.visibility != "public":
        raise HTTPException(
            422, "Les fichiers internes sont exclus des rapports clients."
        )
    attachment.include_in_report = selected
    audit(db, actor, "Sélection de photo du rapport modifiée", kind, parent_id)
    db.commit()
    return attachment_data(attachment)


@router.delete("/{record_id}")
def delete_attachment(
    record_id: int, actor: User = Depends(current_user), db: Session = Depends(get_db)
):
    attachment = db.get(Attachment, record_id)
    if not attachment:
        raise HTTPException(404, "Pièce jointe introuvable.")
    kind, parent_id = attachment_parent(attachment)
    obj = accessible_attachment(db, attachment, actor)
    require_write(kind, obj, actor)
    if actor.role != "admin" and attachment.uploader_id != actor.id:
        raise HTTPException(403, "Vous ne pouvez supprimer que vos propres fichiers.")
    if (kind == "inspections" and obj.published) or (
        kind == "anomalies" and obj.inspection.published
    ):
        raise HTTPException(
            409, "Retirez la publication avant de supprimer une photo du rapport."
        )
    path = settings.storage_path / attachment.storage_key
    audit(db, actor, "Pièce jointe supprimée", kind, parent_id, attachment.filename)
    db.delete(attachment)
    db.commit()
    path.unlink(missing_ok=True)
    return {"message": "La pièce jointe a été supprimée."}
