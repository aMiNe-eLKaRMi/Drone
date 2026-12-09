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
from reportlab.lib.utils import ImageReader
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
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, textColor=FOREST, leading=14,
                             spaceBefore=11, spaceAfter=6),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13,
                               alignment=TA_LEFT),
        "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTED),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12),
        "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=FOREST),
        "kicker_r": ParagraphStyle("kicker_r", fontName="Helvetica-Bold", fontSize=8.5, textColor=MUTED, leading=11,
                                   alignment=2),
        "tile": ParagraphStyle("tile", fontName="Helvetica", fontSize=9, leading=15, textColor=FOREST),
        "caption": ParagraphStyle("caption", fontName="Helvetica", fontSize=7.4, leading=9.2, textColor=colors.HexColor("#33443a")),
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


def _validation_text(snapshot: dict) -> str:
    validators = snapshot.get("validators") or {}
    if not validators:
        return "Aucune photographie validée"
    text = ", ".join(f"{name} ({count})" for name, count in validators.items())
    if snapshot.get("last_validation"):
        text += f" — dernière décision le {_date(snapshot['last_validation'])}"
    return text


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


GRID_GAP = 0.35 * cm


def _stat_tiles(items, width, s):
    """One row of compact figures: value above its label."""
    cells = [[Paragraph(f'<font size="15"><b>{escape(str(v))}</b></font><br/><font size="7.5" color="#6b776f">'
                        f'{escape(k)}</font>', s["tile"]) for k, v in items]]
    table = Table(cells, colWidths=[width / len(items)] * len(items), hAlign="LEFT")
    table.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
                               ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fafbf8")),
                               ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    return table


def _photo_cell(item, col_w, box_h, s):
    """Photo fitted (never cropped nor stretched) in a fixed box, with a short caption."""
    box_w = col_w - 2 * GRID_GAP
    path = settings.storage_path / item["storage_key"]
    visual = None
    if path.is_file():
        try:
            iw, ih = ImageReader(str(path)).getSize()
            scale = min(box_w / iw, box_h / ih)
            visual = Image(str(path), width=iw * scale, height=ih * scale)
        except (OSError, ValueError):
            visual = None
    if visual is None:
        visual = _p("Image indisponible", s["small"])
    parts = (item.get("location") or "").split(" · ")
    building, place = parts[0], " · ".join(parts[1:]) or "—"
    name = item["name"].rsplit(".", 1)[0]
    types = ", ".join(TYPE_LABELS.get(t, t) for t in item.get("types", []))
    caption = Paragraph(f"<b>{escape(name)}</b><br/>{escape(building)} · {escape(place)}<br/>"
                        f'<font color="#a8432f"><b>{escape(types or "—")}</b></font>', s["caption"])
    cell = Table([[visual], [caption]], colWidths=[box_w], rowHeights=[box_h, None])
    cell.setStyle(TableStyle([("ALIGN", (0, 0), (0, 0), "CENTER"), ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
                              ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#f3f5f1")),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (0, 0), 0), ("BOTTOMPADDING", (0, 0), (0, 0), 0),
                              ("TOPPADDING", (0, 1), (0, 1), 4), ("BOTTOMPADDING", (0, 1), (0, 1), 2)]))
    return cell


def _photo_grid(anomalies, width, s):
    """Two photos per row for a few anomalies (more detail), three otherwise.

    Each row is its own flowable so pages fill row by row (no large blank area)
    and the section title can stay with the first row.
    """
    columns = 2 if len(anomalies) <= 4 else 3
    col_w = width / columns
    # Slightly flatter than 4:3 to fit more rows per page; images are fitted
    # inside (letterboxed), never cropped or stretched.
    box_h = (col_w - 2 * GRID_GAP) * 0.62
    cells = [_photo_cell(a, col_w, box_h, s) for a in anomalies]
    rows = []
    for i in range(0, len(cells), columns):
        chunk = cells[i:i + columns]
        row = Table([chunk + [""] * (columns - len(chunk))], colWidths=[col_w] * columns, hAlign="LEFT")
        row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), GRID_GAP),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), GRID_GAP), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), GRID_GAP * 1.4)]))
        rows.append(row)
    return rows, columns


def _locations(anomalies, s, width):
    grouped: dict[str, list] = {}
    for a in anomalies:
        grouped.setdefault(a.get("location") or "—", []).append(a)
    rows = [[_p("Localisation", s["cellb"]), _p("Photos", s["cellb"]), _p("Types confirmés", s["cellb"])]]
    for location, items in sorted(grouped.items()):
        kinds = Counter(t for a in items for t in a.get("types", []))
        rows.append([_p(location, s["cell"]), _p(len(items), s["cell"]),
                     _p(", ".join(f"{TYPE_LABELS.get(t, t)} ({n})" for t, n in kinds.most_common()), s["cell"])])
    return _table(rows, [7.4 * cm, 1.6 * cm, width - 9 * cm], header=True)


def _pairs(items, width, s):
    """Identification as label/value pairs, two per row."""
    rows = []
    for i in range(0, len(items), 2):
        row = []
        for k, v in items[i:i + 2]:
            row += [_p(k, s["cellb"]), _p(v, s["cell"])]
        rows.append(row + [""] * (4 - len(row)))
    lw = 3.3 * cm
    return _table(rows, [lw, width / 2 - lw, lw, width / 2 - lw])


def render(snapshot: dict, version: int | None, viewer_apartments: set[int] | None) -> bytes:
    data = _restrict(snapshot, viewer_apartments) if viewer_apartments is not None else snapshot
    s = _styles()
    final = version is not None and snapshot.get("all_validated")
    ins = data["inspection"]
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=(21 * cm, 29.7 * cm), leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.4 * cm, bottomMargin=1.7 * cm,
                            title=f"Rapport {ins['reference']}" + (f" — V{version}" if version else " — provisoire"),
                            author="Résidia")
    width = 17.8 * cm
    story = [Table([[_p("résidia.", s["brand"]),
                     _p("RAPPORT D’INSPECTION" + (f" · VERSION {version}" if version else ""), s["kicker_r"])]],
                   colWidths=[width / 2, width / 2], style=[("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                                                            ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                                            ("RIGHTPADDING", (0, 0), (-1, -1), 0)]),
             Spacer(1, 6), _p(ins["title"], s["title"])]
    if final:
        banner_text = "Rapport définitif : toutes les photographies ont été validées par un administrateur."
    elif snapshot.get("all_validated"):
        banner_text = "APERÇU AVANT PUBLICATION — toutes les photographies sont validées."
    else:
        banner_text = ("RAPPORT PROVISOIRE — l’inspection n’est pas entièrement validée ; ce document ne peut pas être "
                       "publié comme rapport définitif.")
    banner = Table([[_p(banner_text, s["banner"])]], colWidths=[width])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREEN if final else ORANGE),
                                ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 5),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [banner, Spacer(1, 8)]
    if data.get("client_copy"):
        story += [_p("Version personnelle : seuls vos logements et leurs photographies figurent dans ce document.",
                     s["small"]), Spacer(1, 6)]
    cov = ins.get("coverage") or {}
    buildings = ", ".join(b["code"] for b in data["buildings"]) or "—"
    apartments = ", ".join(f"{a['building_code']}·{a['code']}" for a in data["apartments"]) \
        or "Aucun appartement identifié avec certitude"
    perimeter = []
    if ins.get("drone"):
        perimeter.append(f"{ins.get('sorties') or 0} sortie(s) du drone")
    if cov.get("planned_points"):
        perimeter.append(f"{cov.get('photographed_points') or 0}/{cov['planned_points']} points")
    if cov.get("complete") is False:
        perimeter.append("couverture incomplète")
    identity = [
        ("Référence", ins["reference"]), ("Date de l’inspection", _date(ins.get("date"))),
        ("Résidence", _residence_line(data["residence"])), ("Périmètre", " · ".join(perimeter) or "Inspection sur place"),
        ("Bâtiments", buildings), ("Appartements", apartments),
        ("Généré le", _date(snapshot.get("generated_at"))),
        ("Validation", _validation_text(snapshot)),
    ]
    story += [_p("Identification", s["h2"]), _pairs(identity, width, s)]
    photos = data["photos"]
    validated = [p for p in photos if p.get("status") in ("defect", "no_defect")]
    confirmed = [p for p in validated if p["status"] == "defect"]
    total = len(photos)
    normal = sum(1 for p in validated if p["status"] == "no_defect")
    story += [_p("Synthèse", s["h2"]),
              _stat_tiles([("photographies inspectées", total), ("normales (validées)", normal),
                           ("avec anomalie confirmée", len(confirmed)), ("non validées", total - len(validated))],
                          width, s)]
    by_type = Counter(t for p in confirmed for t in p.get("types", []))
    type_rows = [[_p(TYPE_LABELS[t], s["cellb"]) for t in DEFECT_TYPES],
                 [_p(by_type.get(t, 0), s["cell"]) for t in DEFECT_TYPES]]
    story += [_p("Répartition des anomalies confirmées par type", s["h2"]),
              _table(type_rows, [width / len(DEFECT_TYPES)] * len(DEFECT_TYPES), header=True, zebra=False),
              Spacer(1, 3),
              _p("Une photographie peut présenter plusieurs types. La proposition du référentiel de simulation n’est "
                 "pas une validation : seules les décisions d’un administrateur figurent ici.", s["small"])]
    anomalies = data["anomalies"]
    if anomalies:
        story += [_p("Localisation des anomalies", s["h2"]), _locations(anomalies, s, width)]
    heading = _p(f"Photographies des anomalies confirmées ({len(anomalies)})", s["h2"])
    if not anomalies:
        story += [heading, _p("Aucune anomalie confirmée dans le périmètre de ce document. Les photographies normales "
                              "ne sont pas reproduites ; leur nombre figure dans la synthèse.", s["body"])]
    else:
        rows, _cols = _photo_grid(anomalies, width, s)
        story += [KeepTogether([heading, rows[0]]), *rows[1:]]
        notes = [a for a in anomalies if a.get("note")]
        if notes:
            story += [_p("Commentaires de validation", s["h2"]),
                      _table([[_p(a["name"].rsplit(".", 1)[0], s["cellb"]), _p(a["note"], s["cell"])] for a in notes],
                             [4 * cm, width - 4 * cm])]
    reference = ins["reference"]

    def decorate(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(1.6 * cm, 1.3 * cm, 19.4 * cm, 1.3 * cm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(1.6 * cm, 0.85 * cm, f"Résidia · {reference} · " + (f"Version {version}" if version else "Provisoire")
                          + " · Document privé")
        canvas.drawRightString(19.4 * cm, 0.85 * cm, f"Page {document.page}")
        if not final and not snapshot.get("all_validated"):
            canvas.setFont("Helvetica-Bold", 60)
            canvas.setFillColor(colors.Color(0.75, 0.45, 0.25, alpha=0.08))
            canvas.translate(10.5 * cm, 14 * cm)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "PROVISOIRE")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return out.getvalue()

