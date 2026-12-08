"""PDF report built only from the data of the inspection detail page.

No manual observation or conclusion is needed. Only anomalies VALIDATED by an
administrator are presented as confirmed. A report whose photos are not all
validated is marked « provisoire » and cannot be published. A client's copy
only contains the photos and apartments of their own units.
"""
from __future__ import annotations

from collections import Counter
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select

from ..config import settings
from ..models import Inspection, InspectionPhoto, now
from . import common
from .common import DEFECT_TYPES, TYPE_LABELS

FOREST = colors.HexColor("#173d33")
GREEN = colors.HexColor("#245444")
MINT = colors.HexColor("#eef5e8")
LINE = colors.HexColor("#dfe5dd")
MUTED = colors.HexColor("#6b776f")
ORANGE = colors.HexColor("#b4632f")


def freeze(db, inspection: Inspection, actor) -> dict:
    photos = db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == inspection.id)
                        .order_by(InspectionPhoto.sortie_index, InspectionPhoto.capture_order, InspectionPhoto.id)).all()
    meta = inspection.source_metadata or {}
    residence = inspection.building.residence if inspection.building else None
    building_ids = set(meta.get("planned_buildings") or []) | {p.building_id for p in photos} | {inspection.building_id}
    anomalies = []
    for p in photos:
        if p.validation_status == "validated" and p.final_status == "defect":
            certain = p.apartment_id if p.association_status in ("certain", "corrected") else None
            anomalies.append({"photo_id": p.id, "name": p.business_name, "location": common.location_label(p),
                              "types": list(p.final_types or []), "apartment_id": certain,
                              "storage_key": p.attachment.storage_key,
                              "validated_by": p.validated_by.name if p.validated_by else "",
                              "validated_at": common.iso(p.validated_at), "note": p.note or ""})
    validators = Counter(p.validated_by.name for p in photos if p.validation_status == "validated" and p.validated_by)
    last_validation = max((p.validated_at for p in photos if p.validated_at), default=None)
    return {
        "format": "v3", "generated_at": common.iso(now()), "author": actor.name,
        "residence": {"name": residence.name if residence else "", "address": residence.address if residence else "",
                      "city": residence.city if residence else ""},
        "inspection": {"id": inspection.id, "reference": inspection.reference, "title": inspection.title,
                       "date": (inspection.completed_date or inspection.scheduled_date).isoformat()
                       if (inspection.completed_date or inspection.scheduled_date) else None,
                       "scope": meta.get("scope"), "drone": inspection.source == "drone_mission",
                       "sorties": len(meta.get("sorties") or []),
                       "coverage": {k: meta.get(k) for k in ("complete", "planned_points", "photographed_points",
                                                             "planned_buildings", "photographed_buildings",
                                                             "mission_status")}},
        "buildings": common.building_codes(db, building_ids),
        "apartments": common.apartment_rows(inspection.apartments),
        "photos": [{"apartment_id": p.apartment_id if p.association_status in ("certain", "corrected") else None,
                    "status": p.final_status if p.validation_status == "validated" else None,
                    "types": list(p.final_types or []) if p.validation_status == "validated" else []} for p in photos],
        "anomalies": anomalies,
        "validators": dict(validators), "last_validation": common.iso(last_validation),
        "all_validated": bool(photos) and all(p.validation_status == "validated" for p in photos),
    }


def _restrict(snapshot: dict, allowed: set[int]) -> dict:
    data = dict(snapshot)
    data["photos"] = [p for p in snapshot.get("photos", []) if p.get("apartment_id") in allowed]
    data["anomalies"] = [a for a in snapshot.get("anomalies", []) if a.get("apartment_id") in allowed]
    data["apartments"] = [a for a in snapshot.get("apartments", []) if a["id"] in allowed]
    codes = {a["building_id"] for a in data["apartments"]}
    data["buildings"] = [b for b in snapshot.get("buildings", []) if b["id"] in codes]
    data["client_copy"] = True
    return data


def _styles():
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle("brand", fontName="Helvetica-Bold", fontSize=22, textColor=FOREST, leading=26),
        "kicker": ParagraphStyle("kicker", fontName="Helvetica-Bold", fontSize=8.5, textColor=MUTED, leading=11,
                                 spaceAfter=2),
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=16, textColor=FOREST, leading=20,
                                spaceAfter=6),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12.5, textColor=FOREST, leading=16,
                             spaceBefore=14, spaceAfter=8),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13,
                               alignment=TA_LEFT),
        "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTED),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12),
        "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=FOREST),
        "banner": ParagraphStyle("banner", fontName="Helvetica-Bold", fontSize=9.5, leading=13, textColor=colors.white),
    }


def _p(text, style):
    return Paragraph(escape(str(text if text not in (None, "") else "—")).replace("\n", "<br/>"), style)


def _table(rows, widths, header=False, zebra=True):
    table = Table(rows, colWidths=widths, hAlign="LEFT")
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 7),
             ("RIGHTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 5),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
             ("BOX", (0, 0), (-1, -1), 0.6, LINE)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), MINT)]
    if zebra:
        for i in range(1 if header else 0, len(rows)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#fafbf8")))
    table.setStyle(TableStyle(style))
    return table


def _date(value: str | None) -> str:
    if not value:
        return "—"
    day = value[:10].split("-")
    text = f"{day[2]}/{day[1]}/{day[0]}" if len(day) == 3 else value
    return text + (f" à {value[11:16]}" if len(value) > 15 else "")


def _residence_line(residence: dict) -> str:
    """Name, then address and city, skipping a part that only repeats the name."""
    name = residence.get("name") or ""
    parts = [name] + [x for x in (residence.get("address"), residence.get("city")) if x and not (name and x.startswith(name))]
    return " — ".join(x for x in parts if x) or "—"


def render(snapshot: dict, version: int | None, viewer_apartments: set[int] | None) -> bytes:
    data = _restrict(snapshot, viewer_apartments) if viewer_apartments is not None else snapshot
    s = _styles()
    final = version is not None and snapshot.get("all_validated")
    ins = data["inspection"]
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=(21 * cm, 29.7 * cm), leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.7 * cm, bottomMargin=1.8 * cm,
                            title=f"Rapport {ins['reference']}" + (f" — V{version}" if version else " — provisoire"),
                            author="Résidia")
    width = 17.4 * cm
    story = [_p("résidia.", s["brand"]), Spacer(1, 6),
             _p("RAPPORT D’INSPECTION" + (f" — VERSION {version}" if version else ""), s["kicker"]),
             _p(ins["title"], s["title"])]
    if final:
        banner_text = "Rapport définitif : toutes les photographies ont été validées par un administrateur."
    elif snapshot.get("all_validated"):
        banner_text = "APERÇU AVANT PUBLICATION — toutes les photographies sont validées ; publiez pour obtenir la version définitive."
    else:
        banner_text = ("RAPPORT PROVISOIRE — l’inspection n’est pas entièrement validée ; ce document ne peut pas être "
                       "publié comme rapport définitif.")
    banner = Table([[_p(banner_text, s["banner"])]], colWidths=[width])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREEN if final else ORANGE),
                                ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story += [banner, Spacer(1, 12)]
    if data.get("client_copy"):
        story += [_p("Version personnelle : seuls vos logements et leurs photographies figurent dans ce document.",
                     s["small"]), Spacer(1, 8)]
    cov = ins.get("coverage") or {}
    buildings = ", ".join(f"Bâtiment {b['code']}" for b in data["buildings"]) or "—"
    apartments = ", ".join(f"{a['building_code']} · {a['code']} ({common.floor_label(a['floor'])})"
                           for a in data["apartments"]) or "Aucun appartement identifié avec certitude"
    perimeter = []
    if ins.get("drone"):
        perimeter.append(f"{ins.get('sorties') or 0} sortie(s) du drone")
    if cov.get("planned_points"):
        perimeter.append(f"{cov.get('photographed_points') or 0} point(s) photographié(s) sur {cov['planned_points']} prévus")
    if cov.get("complete") is False:
        perimeter.append("couverture incomplète")
    residence = data["residence"]
    identity = [
        ("Résidence", _residence_line(residence)),
        ("Référence", ins["reference"]), ("Date de l’inspection", _date(ins.get("date"))),
        ("Bâtiments concernés", buildings), ("Appartements concernés", apartments),
        ("Périmètre réellement inspecté", " · ".join(perimeter) or "Inspection sur place"),
        ("Date de génération", _date(snapshot.get("generated_at"))),
    ]
    story += [_p("Identification", s["h2"]),
              _table([[_p(k, s["cellb"]), _p(v, s["cell"])] for k, v in identity], [5 * cm, width - 5 * cm])]
    photos = data["photos"]
    validated = [p for p in photos if p.get("status") in ("defect", "no_defect")]
    confirmed = [p for p in validated if p["status"] == "defect"]
    total = len(photos)
    summary = [("Photographies au total", total), ("Photographies validées", f"{len(validated)} sur {total}"),
               ("Sans anomalie (validées)", sum(1 for p in validated if p["status"] == "no_defect")),
               ("Avec anomalie confirmée", len(confirmed)),
               ("Non validées ou à examiner", total - len(validated))]
    story += [_p("Synthèse", s["h2"]),
              _table([[_p(k, s["cellb"]), _p(v, s["cell"])] for k, v in summary], [9 * cm, width - 9 * cm])]
    by_type = Counter(t for p in confirmed for t in p.get("types", []))
    rows = [[_p("Type d’anomalie", s["cellb"]), _p("Photographies concernées", s["cellb"])]]
    rows += [[_p(TYPE_LABELS[t], s["cell"]), _p(by_type.get(t, 0), s["cell"])] for t in DEFECT_TYPES]
    story += [_p("Répartition des anomalies confirmées par type", s["h2"]),
              _table(rows, [9 * cm, width - 9 * cm], header=True)]
    validators = snapshot.get("validators") or {}
    story += [_p("Validation administrative", s["h2"]),
              _p(("Validé par " + ", ".join(f"{name} ({count} photo(s))" for name, count in validators.items())
                  if validators else "Aucune photographie validée à ce jour.")
                 + (f" — dernière décision le {_date(snapshot.get('last_validation'))}." if snapshot.get("last_validation") else ""),
                 s["body"]),
              _p("La classification proposée par la référence de simulation n’est pas une validation : seules les "
                 "décisions d’un administrateur sont reprises comme anomalies confirmées.", s["small"])]
    anomalies = data["anomalies"]
    story.append(_p(f"Anomalies confirmées ({len(anomalies)})", s["h2"]))
    if not anomalies:
        story.append(_p("Aucune anomalie confirmée dans le périmètre de ce document.", s["body"]))
    for item in anomalies:
        block = []
        path = settings.storage_path / item["storage_key"]
        if path.is_file():
            try:
                image = Image(str(path))
                image._restrictSize(width, 8.6 * cm)
                image.hAlign = "LEFT"
                block.append(image)
            except OSError:
                block.append(_p("Image illisible.", s["small"]))
        else:
            block.append(_p("Fichier de la photographie indisponible.", s["small"]))
        block.append(Spacer(1, 4))
        details = [("Photographie", item["name"]), ("Localisation", item["location"]),
                   ("Type(s)", ", ".join(TYPE_LABELS.get(t, t) for t in item["types"])),
                   ("Validée par", f"{item.get('validated_by') or '—'} le {_date(item.get('validated_at'))}")]
        if item.get("note"):
            details.append(("Commentaire", item["note"]))
        block.append(_table([[_p(k, s["cellb"]), _p(v, s["cell"])] for k, v in details], [3.6 * cm, width - 3.6 * cm],
                            zebra=False))
        block.append(Spacer(1, 14))
        story.append(KeepTogether(block))
    reference = ins["reference"]

    def decorate(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(1.8 * cm, 1.35 * cm, 19.2 * cm, 1.35 * cm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(1.8 * cm, 0.9 * cm, f"Résidia · {reference} · " + (f"Version {version}" if version else "Provisoire")
                          + " · Document privé")
        canvas.drawRightString(19.2 * cm, 0.9 * cm, f"Page {document.page}")
        if not final and not snapshot.get("all_validated"):
            canvas.setFont("Helvetica-Bold", 60)
            canvas.setFillColor(colors.Color(0.75, 0.45, 0.25, alpha=0.08))
            canvas.translate(10.5 * cm, 14 * cm)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "PROVISOIRE")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return out.getvalue()

