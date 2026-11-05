"""Idempotent, development-only demonstration data. Never seeded on import."""

from datetime import date, timedelta
from sqlalchemy import select
from .config import settings
from .database import SessionLocal
from .models import (
    Apartment,
    Anomaly,
    AuditLog,
    Building,
    Inspection,
    Intervention,
    Notification,
    Purchase,
    Report,
    Residence,
    StatusChange,
    Ticket,
    User,
    now,
)
from .security import hasher


def seed(db):
    if db.scalar(select(User.id).limit(1)):
        if settings.demo_seed:
            from .seed_v2 import extend_demo

            extend_demo(db)
            db.commit()
        return False
    today = date.today()
    password = hasher.hash(settings.demo_password)

    def user(name, email, role, **kwargs):
        u = User(
            name=name,
            email=email,
            role=role,
            password_hash=password,
            activated=True,
            **kwargs,
        )
        db.add(u)
        db.flush()
        return u

    admin = user("Lina Benali", "admin@residia.demo", "admin", phone="+212 661 000 101")
    c1 = user(
        "Yasmine El Amrani", "yasmine@residia.demo", "client", phone="+212 661 000 201"
    )
    c2 = user("Mehdi Tazi", "mehdi@residia.demo", "client", phone="+212 661 000 202")
    c3 = user("Salma Berrada", "salma@residia.demo", "client", phone="+212 661 000 203")
    c4 = user("Omar Alami", "omar@residia.demo", "client")
    tech1 = user(
        "Amine Idrissi",
        "amine@residia.demo",
        "technician",
        specialty="Plomberie et étanchéité",
        phone="+212 661 000 301",
    )
    tech2 = user(
        "Nora Mansouri",
        "nora@residia.demo",
        "technician",
        specialty="Structure et revêtements",
        phone="+212 661 000 302",
    )
    r1 = Residence(
        name="Les Jardins d’Anfa",
        address="Boulevard de l’Atlantique, Casablanca",
        description="Une résidence contemporaine au cœur d’Anfa. Jardins partagés, terrasses et conciergerie.",
    )
    r2 = Residence(
        name="Le Clos des Oliviers",
        address="Avenue Mohammed VI, Marrakech",
        description="Un ensemble résidentiel à taille humaine, organisé autour d’un jardin d’oliviers.",
    )
    db.add_all([r1, r2])
    db.flush()
    buildings = []
    for r, names in (
        (r1, ["Bâtiment A · Jasmin", "Bâtiment B · Iris"]),
        (r2, ["Bâtiment C · Olivier", "Bâtiment D · Cèdre"]),
    ):
        for name in names:
            b = Building(
                residence_id=r.id,
                name=name,
                description="Accès sécurisé et parties communes entretenues.",
            )
            db.add(b)
            db.flush()
            buildings.append(b)
    apts = []
    for i, building in enumerate(buildings):
        letter = "ABCD"[i]
        for j in range(1, 5):
            a = Apartment(
                building_id=building.id,
                reference=f"{letter}-{j}0{j}",
                floor=j,
                surface=72 + j * 13 + i * 4,
                rooms=2 + j % 3,
                description="Appartement lumineux avec balcon. Finitions contemporaines et vue dégagée.",
            )
            db.add(a)
            db.flush()
            apts.append(a)
    clients = [c1, c2, c3, c4, c1, c3, c2, c4, c2, c3, c4, c1]
    for index, (apt, client) in enumerate(zip(apts[:12], clients)):
        db.add(
            Purchase(
                client_id=client.id,
                apartment_id=apt.id,
                reference=f"ACT-2026-{index + 1:04}",
                purchase_date=today - timedelta(days=160 - index * 7),
            )
        )
    inspections = []
    first_report_id = None
    specs = [
        (
            "Contrôle d’étanchéité des façades",
            buildings[0],
            apts[0:3],
            -5,
            "completed",
            "facade",
        ),
        (
            "Visite préventive des parties communes",
            buildings[1],
            apts[4:8],
            2,
            "planned",
            "common",
        ),
        (
            "Inspection des balcons et garde-corps",
            buildings[2],
            apts[8:12],
            4,
            "planned",
            "facade",
        ),
        (
            "Contrôle des revêtements extérieurs",
            buildings[3],
            apts[12:16],
            7,
            "planned",
            "building",
        ),
        (
            "Diagnostic humidité · Appartement A-202",
            buildings[0],
            [apts[1]],
            -1,
            "in_progress",
            "apartment",
        ),
        (
            "Visite de suivi des terrasses",
            buildings[1],
            [apts[4]],
            -12,
            "completed",
            "apartment",
        ),
    ]
    for index, (title, building, apartments, days, status, target) in enumerate(specs):
        inspection = Inspection(
            reference=f"INS-2026-{index + 1:04}",
            title=title,
            building_id=building.id,
            target_type=target,
            location="Façade nord" if target == "facade" else "Zone de visite",
            responsible_id=admin.id,
            scheduled_date=today + timedelta(days=days),
            completed_date=(
                today + timedelta(days=days) if status == "completed" else None
            ),
            status=status,
            observations="Visite visuelle réalisée sur site. Vérification des joints, revêtements et zones exposées.",
            conclusion=(
                "Une maintenance localisée est recommandée. Un contrôle de suivi sera programmé après intervention."
                if status == "completed"
                else ""
            ),
            published=status == "completed",
            review_status="approved" if status == "completed" else "draft",
            apartments=apartments,
        )
        db.add(inspection)
        db.flush()
        inspections.append(inspection)
        if inspection.published:
            report = Report(inspection_id=inspection.id, generated_by=admin.id)
            db.add(report)
            db.flush()
            if index == 0:
                first_report_id = report.id
    anomalies = []
    for index, (title, category, severity, apt, ins, status) in enumerate(
        [
            (
                "Infiltration au joint de façade",
                "humidity",
                "high",
                apts[0],
                inspections[0],
                "in_progress",
            ),
            (
                "Fissure du revêtement extérieur",
                "crack",
                "medium",
                apts[1],
                inspections[0],
                "confirmed",
            ),
            (
                "Corrosion du garde-corps",
                "corrosion",
                "critical",
                apts[2],
                inspections[0],
                "confirmed",
            ),
            (
                "Joint de terrasse dégradé",
                "detachment",
                "low",
                apts[4],
                inspections[5],
                "resolved",
            ),
            (
                "Trace d’humidité à examiner",
                "humidity",
                "medium",
                apts[1],
                inspections[4],
                "to_review",
            ),
        ]
    ):
        anomaly = Anomaly(
            inspection_id=ins.id,
            title=title,
            category=category,
            description="Observation manuelle de démonstration. Défaut localisé à contrôler et à traiter selon le diagnostic terrain.",
            severity=severity,
            location="Façade nord, près du balcon",
            status=status,
            resolution_status="legacy_unverified" if status == "resolved" else "open",
            apartments=[apt],
            recipients=[apt],
        )
        db.add(anomaly)
        db.flush()
        anomalies.append(anomaly)
    tickets = []
    for title, apt, client, category, status in [
        ("Fuite sous l’évier de la cuisine", apts[0], c1, "humidity", "in_progress"),
        ("Décollement de peinture dans l’entrée", apts[2], c3, "detachment", "new"),
        ("Joint de fenêtre à vérifier", apts[8], c2, "other", "reviewed"),
    ]:
        ticket = Ticket(
            client_id=client.id,
            apartment_id=apt.id,
            title=title,
            category=category,
            description="Un problème a été constaté dans l’appartement. Merci de prévoir une visite pour vérifier son origine.",
            availability="Du lundi au vendredi après 16 h",
            status=status,
        )
        db.add(ticket)
        db.flush()
        tickets.append(ticket)
    intervention_specs = [
        (
            "Reprise de l’étanchéité de façade",
            apts[0],
            tech1,
            "high",
            "in_progress",
            -1,
            None,
            anomalies[0],
        ),
        (
            "Réparation de la fuite sous évier",
            apts[0],
            tech1,
            "high",
            "planned",
            1,
            tickets[0],
            None,
        ),
        (
            "Traitement du garde-corps",
            apts[2],
            tech2,
            "critical",
            "planned",
            -2,
            None,
            anomalies[2],
        ),
        (
            "Reprise du revêtement de façade",
            apts[1],
            None,
            "medium",
            "to_schedule",
            None,
            None,
            anomalies[1],
        ),
        (
            "Remplacement du joint de terrasse",
            apts[4],
            tech1,
            "low",
            "closed",
            -8,
            None,
            anomalies[3],
        ),
        (
            "Contrôle des joints de fenêtre",
            apts[8],
            tech2,
            "medium",
            "completed",
            -3,
            tickets[2],
            None,
        ),
    ]
    intervention_ids = []
    for index, (title, apt, tech, priority, status, days, ticket, anomaly) in enumerate(
        intervention_specs
    ):
        intervention = Intervention(
            reference=f"INT-2026-{index + 1:04}",
            title=title,
            apartment_id=apt.id,
            building_id=apt.building_id,
            technician_id=tech.id if tech else None,
            priority=priority,
            status=status,
            scheduled_date=today + timedelta(days=days) if days is not None else None,
            description="Visite sur place, diagnostic et réparation localisée. Protéger la zone de travail et vérifier le résultat avec le résident.",
            ticket_id=ticket.id if ticket else None,
            anomaly_id=anomaly.id if anomaly else None,
            completion_report=(
                "Travaux réalisés. Vérification visuelle et test d’étanchéité effectués. Zone nettoyée et remise en état."
                if status in {"completed", "closed"}
                else ""
            ),
            started_at=(
                now() - timedelta(days=3)
                if status in {"in_progress", "completed", "closed"}
                else None
            ),
            finished_at=(
                now() - timedelta(days=1) if status in {"completed", "closed"} else None
            ),
        )
        intervention.recipients = [apt]
        db.add(intervention)
        db.flush()
        intervention_ids.append(intervention.id)
        db.add(
            StatusChange(
                intervention_id=intervention.id, actor_id=admin.id, new_status=status
            )
        )
        db.add(
            AuditLog(
                actor_id=admin.id,
                action="Intervention créée",
                resource_type="interventions",
                resource_id=intervention.id,
                detail=title,
                created_at=now() - timedelta(hours=index * 2),
            )
        )
        if tech:
            db.add(
                Notification(
                    user_id=tech.id,
                    title="Une intervention vous est affectée",
                    body=title,
                    resource_type="interventions",
                    resource_id=intervention.id,
                )
            )
    db.add(
        Notification(
            user_id=c1.id,
            title="Votre rapport d’inspection est disponible",
            body=inspections[0].title,
            resource_type="reports",
            resource_id=first_report_id,
            apartment_id=apts[0].id,
        )
    )
    db.add(
        Notification(
            user_id=admin.id,
            title="Un compte rendu attend votre validation",
            body="Contrôle des joints de fenêtre",
            resource_type="interventions",
            resource_id=intervention_ids[-1],
        )
    )
    db.add(
        Notification(
            user_id=admin.id,
            title="Nouveau signalement client",
            body=tickets[1].title,
            resource_type="tickets",
            resource_id=tickets[1].id,
        )
    )
    db.flush()
    from .report_versions import freeze_report

    for report in db.scalars(select(Report)):
        if not report.snapshot:
            freeze_report(db, report)
    from .seed_v2 import extend_demo

    extend_demo(db)
    db.commit()
    return True


if __name__ == "__main__":
    if settings.environment != "development" or not settings.demo_seed:
        print(
            "Démonstration désactivée (DEMO_SEED=true et ENVIRONMENT=development requis)."
        )
    else:
        with SessionLocal() as db:
            created = seed(db)
            print(
                "Données fictives de démonstration créées."
                if created
                else "Base déjà initialisée : aucune donnée modifiée."
            )
