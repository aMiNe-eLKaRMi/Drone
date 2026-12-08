"""Render immutable published content; private notes are never collected into snapshots."""

from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from .config import settings
from .report_versions import visible_snapshot

LABELS = {
    "low": "Faible",
    "medium": "Moyenne",
    "high": "Élevée",
    "critical": "Critique",
    "crack": "Fissure",
    "humidity": "Humidité",
    "corrosion": "Corrosion",
    "detachment": "Décollement",
    "erosion": "Érosion",
    "other": "Autre",
    "to_schedule": "À planifier",
    "planned": "Planifiée",
    "in_progress": "En cours",
    "on_hold": "En attente",
    "completed": "Travaux terminés, à valider",
    "closed": "Travaux clôturés",
    "cancelled": "Annulée",
    "to_review": "À examiner",
    "confirmed": "Confirmée",
    "resolved": "Résolue",
}


def build_pdf(db, report, viewer):
    snap = visible_snapshot(db, report, viewer)
    ins = snap["inspection"]
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="Brand",
            fontName="Helvetica-Bold",
            fontSize=27,
            textColor=colors.HexColor("#183d35"),
            spaceAfter=18,
        )
    )
    styles["BodyText"].leading = 15
    out = BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=(21 * cm, 29.7 * cm),
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=f"Rapport {ins['reference']} — V{report.version}",
        author="Résidia",
    )

    def p(value, style="BodyText"):
        return Paragraph(
            escape(str(value or "Non renseigné")).replace("\n", "<br/>"), styles[style]
        )

    story = [
        p("résidia.", "Brand"),
        p(f"RAPPORT D’INSPECTION — VERSION {report.version}", "Heading2"),
        p(ins["title"], "Title"),
        p(f"Référence : {ins['reference']}"),
        p(f"Résidence : {ins['residence_name']}"),
        p(
            f"Bâtiment : {ins['building_name']} — {ins.get('zone_name') or ins.get('location','')}"
        ),
        p(f"Date : {ins.get('completed_date') or ins.get('scheduled_date')}"),
        p(f"Responsable : {ins.get('responsible_name','')}"),
        p(f"Auteur de publication : {snap.get('author_name','')}"),
        p(f"Publication : {report.published_at:%d/%m/%Y %H:%M} UTC"),
        Spacer(1, 0.4 * cm),
        p("Observations", "Heading2"),
        p(ins.get("observations")),
        p("Anomalies constatées", "Heading2"),
    ]
    for a in snap.get("anomalies", []):
        story.extend(
            [
                p(
                    f"{a['title']} — Gravité : {LABELS.get(a['severity'],a['severity'])}",
                    "Heading3",
                ),
                p(
                    f"{LABELS.get(a['category'],a['category'])} · {a.get('location','')}"
                ),
            ]
        )
        # Versions published before 30 Nov 2026 lack these fields: nothing is invented.
        if a.get("status"):
            story.append(p(f"État : {LABELS.get(a['status'], a['status'])}"))
        if a.get("apartment_codes"):
            story.append(p("Logement(s) concerné(s) : " + ", ".join(sorted(a["apartment_codes"].values()))))
        if a.get("source") == "simulator_yolo":
            story.append(p("Origine : détection automatique (YOLO) lors d’une inspection par drone ; "
                           "état et logements fixés par revue humaine d’un administrateur."))
        elif a.get("source") == "ai_reference":
            story.append(p("Origine : correspondance avec une référence visuelle préannotée de l’environnement simulé "
                           "(photographie du drone) ; constat validé par un administrateur."))
        elif a.get("source") == "ai_groq":
            story.append(p("Origine : analyse post-vol d’une photographie du drone par un modèle de vision (Groq) ; "
                           "constat validé par un administrateur."))
        story.append(p(a["description"]))
    if not snap.get("anomalies"):
        story.append(p("Aucune anomalie publiée concernant vos biens."))
    story.append(p("Interventions associées", "Heading2"))
    for i in snap.get("interventions", []):
        story.extend(
            [
                p(f"{i['reference']} — {i['title']}", "Heading3"),
                p(LABELS.get(i["status"], i["status"])),
                p(i["description"]),
            ]
        )
    if not snap.get("interventions"):
        story.append(p("Aucune intervention associée dans cette version."))
    if snap.get("photos"):
        story.append(p("Photographies sélectionnées", "Heading2"))
    for photo in snap.get("photos", []):
        path = settings.storage_path / photo["storage_key"]
        if path.is_file():
            img = Image(str(path))
            img._restrictSize(15 * cm, 10 * cm)
            story.extend([img, p(photo["filename"]), Spacer(1, 0.3 * cm)])
    story.extend(
        [
            p("Conclusion", "Heading2"),
            p(ins.get("conclusion")),
            Spacer(1, 0.5 * cm),
            p(
                "Cette version conserve le contenu retenu lors de sa publication. La clôture de travaux ne constitue pas, à elle seule, une confirmation de résolution.",
                "Italic",
            ),
        ]
    )
    if snap.get("legacy"):
        story.append(
            p(
                "Version V1 figée lors de la migration ; l’historique antérieur ne permet pas de reconstituer une validation distincte.",
                "Italic",
            )
        )

    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(
            2 * cm, cm, f"Résidia · Document privé · Version {report.version}"
        )
        canvas.drawRightString(19 * cm, cm, str(document.page))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
