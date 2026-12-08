from datetime import date, timedelta, timezone
from io import BytesIO
from unittest.mock import patch
from pypdf import PdfReader
from app.database import SessionLocal
from app.models import (
    EmailDelivery,
    now,
)
from test_workflows import assert_ok, image_file


def zone(client, auth):
    return next(
        z
        for z in assert_ok(client.get("/api/zones", headers=auth["admin"]))["items"]
        if z["kind"] == "roof"
    )


def inspection(client, auth, ids, recipients=None, responsible="amine"):
    return assert_ok(
        client.post(
            "/api/inspections",
            headers=auth["admin"],
            json=dict(
                title="Contrôle manuel V2",
                building_id=ids["building"],
                zone_id=zone(client, auth)["id"],
                target_type="common",
                responsible_id=ids["user"][responsible],
                apartment_ids=recipients or [ids["apt"]["A-101"]],
                scheduled_date=str(date.today()),
                completed_date=str(date.today()),
                status="completed",
                observations="Observations initiales de toiture.",
                conclusion="Contrôle manuel terminé.",
            ),
        ),
        201,
    )


def publish(client, auth, ident):
    assert_ok(client.post(f"/api/inspections/{ident}/submit", headers=auth["admin"]))
    assert_ok(
        client.post(
            f"/api/inspections/{ident}/review",
            headers=auth["admin"],
            json={"decision": "approve", "reason": "Constats vérifiés par la société."},
        )
    )
    return assert_ok(
        client.post(f"/api/inspections/{ident}/publish", headers=auth["admin"])
    )


def close(client, auth, ident):
    assert_ok(
        client.post(
            f"/api/interventions/{ident}/progress",
            headers=auth["tech"],
            json={"status": "in_progress"},
        )
    )
    assert_ok(
        client.post(
            f"/api/interventions/{ident}/progress",
            headers=auth["tech"],
            json={
                "status": "completed",
                "completion_report": "Travaux réalisés et résultat technique documenté.",
            },
        )
    )
    return assert_ok(
        client.post(
            f"/api/interventions/{ident}/progress",
            headers=auth["admin"],
            json={"status": "closed"},
        )
    )


def create_work(client, auth, ids, **extra):
    payload = dict(
        title="Travaux indépendants V2",
        building_id=ids["building"],
        apartment_id=ids["apt"]["A-101"],
        technician_id=ids["user"]["amine"],
        scheduled_date=str(date.today()),
        description="Vérification et traitement de la zone concernée.",
    )
    payload.update(extra)
    # Independent creation is closed to the API since gg0108; the legacy
    # workflows (reopen, appointments…) still apply to existing interventions.
    from tests.conftest import create_legacy_intervention
    return create_legacy_intervention(payload)


def text_pdf(response):
    assert response.status_code == 200, response.text
    return " ".join(
        p.extract_text() for p in PdfReader(BytesIO(response.content)).pages
    )


def test_technician_inspection_submission_review_and_publication(client, auth, ids):
    ins = inspection(client, auth, ids)
    ident = ins["id"]
    assert (
        client.get(f"/api/inspections/{ident}", headers=auth["other_tech"]).status_code
        == 404
    )
    assert (
        client.get(f"/api/inspections/{ident}", headers=auth["client"]).status_code
        == 404
    )
    assert_ok(
        client.post(
            f"/api/inspections/{ident}/work",
            headers=auth["tech"],
            json={
                "observations": "Contrôle effectué manuellement par le responsable.",
                "conclusion": "Une reprise de joint est proposée.",
                "status": "completed",
                "completed_date": str(date.today()),
            },
        )
    )
    proposed = assert_ok(
        client.post(
            "/api/anomalies",
            headers=auth["tech"],
            json=dict(
                inspection_id=ident,
                title="Défaut commun proposé",
                category="humidity",
                description="Humidité sur la toiture commune.",
                location="Acrotère nord",
                severity="high",
                zone_id=ins["zone_id"],
                apartment_ids=[],
                recipient_apartment_ids=[ids["apt"]["A-101"]],
            ),
        ),
        201,
    )
    assert proposed["apartment_ids"] == []
    assert (
        client.post(
            f"/api/inspections/{ident}/publish", headers=auth["tech"]
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/inspections/{ident}/publish", headers=auth["admin"]
        ).status_code
        == 422
    )
    assert_ok(client.post(f"/api/inspections/{ident}/submit", headers=auth["tech"]))
    assert (
        client.post(
            f"/api/inspections/{ident}/work",
            headers=auth["tech"],
            json={"observations": "Mutation après soumission"},
        ).status_code
        == 409
    )
    assert_ok(
        client.post(
            f"/api/inspections/{ident}/review",
            headers=auth["admin"],
            json={
                "decision": "request_changes",
                "reason": "Précisez la localisation du joint.",
            },
        )
    )
    assert_ok(
        client.post(
            f"/api/inspections/{ident}/work",
            headers=auth["tech"],
            json={
                "observations": "Acrotère nord, joint vertical numéro 2.",
                "conclusion": "Reprendre le joint.",
                "status": "completed",
                "completed_date": str(date.today()),
            },
        )
    )
    assert_ok(client.post(f"/api/inspections/{ident}/submit", headers=auth["tech"]))
    assert_ok(
        client.post(
            f"/api/inspections/{ident}/review",
            headers=auth["admin"],
            json={"decision": "approve"},
        )
    )
    report = assert_ok(
        client.post(f"/api/inspections/{ident}/publish", headers=auth["admin"])
    )
    assert report["version"] == 1
    assert_ok(client.get(f'/api/anomalies/{proposed["id"]}', headers=auth["client"]))
    assert (
        client.get(
            f'/api/anomalies/{proposed["id"]}', headers=auth["other"]
        ).status_code
        == 404
    )
    assert "Défaut commun proposé" in text_pdf(
        client.get(f'/api/reports/{report["id"]}/pdf', headers=auth["client"])
    )


def test_closure_never_automatically_resolves_and_client_confirmation(
    client, auth, ids
):
    ident = ids["intervention"]["INT-2026-0002"]
    close(client, auth, ident)
    ticket = assert_ok(
        client.get(f'/api/tickets/{ids["ticket"]}', headers=auth["client"])
    )
    assert ticket["status"] == "in_progress" and ticket["resolution_status"] == "open"
    assert (
        client.post(
            f'/api/tickets/{ticket["id"]}/resolution',
            headers=auth["client"],
            json={"decision": "confirm"},
        ).status_code
        == 409
    )
    assert_ok(
        client.post(
            f'/api/tickets/{ticket["id"]}/resolution',
            headers=auth["admin"],
            json={
                "decision": "request_confirmation",
                "reason": "Compte rendu contrôlé ; avis client attendu.",
            },
        )
    )
    assert (
        client.post(
            f'/api/tickets/{ticket["id"]}/resolution',
            headers=auth["admin"],
            json={
                "decision": "resolve",
                "reason": "Tentative sans réponse ni dérogation.",
            },
        ).status_code
        == 409
    )
    result = assert_ok(
        client.post(
            f'/api/tickets/{ticket["id"]}/resolution',
            headers=auth["client"],
            json={"decision": "confirm"},
        )
    )
    assert result["status"] == "resolved"
    assert result["resolution_decisions"][-1]["actor_name"] == "Yasmine El Amrani"


def test_admin_resolution_after_deadline_requires_reason_author_and_date(
    client, auth, ids
):
    close(client, auth, ids["intervention"]["INT-2026-0002"])
    target = f'/api/tickets/{ids["ticket"]}/resolution'
    assert_ok(
        client.post(
            target,
            headers=auth["admin"],
            json={
                "decision": "request_confirmation",
                "reason": "Fin de travaux examinée ; confirmation attendue.",
            },
        )
    )
    with SessionLocal() as db:
        from app.models import Ticket

        db.get(Ticket, ids["ticket"]).confirmation_due_at = now() - timedelta(days=1)
        db.commit()
    assert (
        client.post(
            target, headers=auth["admin"], json={"decision": "resolve", "reason": ""}
        ).status_code
        == 422
    )
    resolved = assert_ok(
        client.post(
            target,
            headers=auth["admin"],
            json={
                "decision": "resolve",
                "reason": "Délai de sept jours dépassé ; contrôle du résultat documenté par la société.",
            },
        )
    )
    last = resolved["resolution_decisions"][-1]
    assert (
        resolved["status"] == "resolved"
        and last["actor_name"] == "Lina Benali"
        and last["created_at"]
        and last["reason"]
    )


def test_required_control_visit_must_be_completed_and_approved(client, auth, ids):
    close(client, auth, ids["intervention"]["INT-2026-0002"])
    ins = assert_ok(
        client.post(
            f'/api/tickets/{ids["ticket"]}/control-visit',
            headers=auth["admin"],
            json={
                "responsible_id": ids["user"]["amine"],
                "scheduled_date": str(date.today()),
                "reason": "Vérifier sur place que l’infiltration a disparu.",
            },
        ),
        201,
    )
    payload = {
        "decision": "resolve",
        "override_client": True,
        "reason": "Décision administrative motivée après contrôle.",
    }
    assert (
        client.post(
            f'/api/tickets/{ids["ticket"]}/resolution',
            headers=auth["admin"],
            json=payload,
        ).status_code
        == 409
    )
    assert_ok(
        client.post(
            f'/api/inspections/{ins["id"]}/work',
            headers=auth["tech"],
            json={
                "status": "completed",
                "completed_date": str(date.today()),
                "observations": "Contrôle d’étanchéité effectué sur place.",
                "conclusion": "Aucune fuite observée pendant les essais.",
            },
        )
    )
    assert_ok(client.post(f'/api/inspections/{ins["id"]}/submit', headers=auth["tech"]))
    assert_ok(
        client.post(
            f'/api/inspections/{ins["id"]}/review',
            headers=auth["admin"],
            json={"decision": "approve"},
        )
    )
    assert_ok(
        client.post(
            f'/api/tickets/{ids["ticket"]}/resolution',
            headers=auth["admin"],
            json=payload,
        )
    )


def test_reopen_request_photo_rejection_and_original_history_preserved(
    client, auth, ids
):
    ident = ids["intervention"]["INT-2026-0005"]
    before = assert_ok(
        client.get(f"/api/interventions/{ident}", headers=auth["client"])
    )
    req = assert_ok(
        client.post(
            f"/api/interventions/{ident}/reopen",
            headers=auth["client"],
            json={"reason": "Le joint laisse encore passer de l’eau après la pluie."},
        ),
        201,
    )
    assert (
        client.post(
            f"/api/interventions/{ident}/reopen",
            headers=auth["client"],
            json={"reason": "La même fuite persiste toujours."},
        ).status_code
        == 409
    )
    assert (
        client.get(f'/api/reopens/{req["id"]}', headers=auth["other"]).status_code
        == 404
    )
    photo = assert_ok(
        client.post(
            "/api/attachments",
            headers=auth["client"],
            data={"resource_type": "reopens", "resource_id": req["id"]},
            files={"file": ("reprise.png", image_file(), "image/png")},
        ),
        201,
    )
    assert (
        client.get(f'/api/attachments/{photo["id"]}', headers=auth["other"]).status_code
        == 404
    )
    assert (
        client.post(
            f'/api/reopens/{req["id"]}/decision',
            headers=auth["admin"],
            json={"status": "rejected", "reason": ""},
        ).status_code
        == 422
    )
    decision = assert_ok(
        client.post(
            f'/api/reopens/{req["id"]}/decision',
            headers=auth["admin"],
            json={
                "status": "rejected",
                "reason": "Une visite a montré que la trace était ancienne et sèche.",
            },
        )
    )
    assert (
        decision["decision_reason"]
        in assert_ok(client.get(f'/api/reopens/{req["id"]}', headers=auth["client"]))[
            "decision_reason"
        ]
    )
    after = assert_ok(client.get(f"/api/interventions/{ident}", headers=auth["client"]))
    assert after["status"] == "closed" and after["history"] == before["history"]


def test_common_signalement_stays_private_between_owners(client, auth, ids):
    zid = zone(client, auth)["id"]
    payload = dict(
        zone_id=zid,
        title="Bruit dans le local commun",
        category="other",
        description="Un bruit inhabituel est audible depuis la zone commune.",
        submission_key="common-private-submission-01",
    )
    ticket = assert_ok(
        client.post("/api/tickets", headers=auth["client"], json=payload), 201
    )
    same = assert_ok(
        client.post("/api/tickets", headers=auth["client"], json=payload), 201
    )
    assert (
        ticket["id"] == same["id"]
        and ticket["apartment_id"] is None
        and ticket["reference"]
    )
    assert (
        client.get(f'/api/tickets/{ticket["id"]}', headers=auth["other"]).status_code
        == 404
    )
    work = create_work(
        client,
        auth,
        ids,
        apartment_id=None,
        zone_id=zid,
        ticket_id=ticket["id"],
        location="Toiture",
    )
    assert_ok(client.get(f'/api/interventions/{work["id"]}', headers=auth["client"]))
    assert (
        client.get(
            f'/api/interventions/{work["id"]}', headers=auth["other"]
        ).status_code
        == 404
    )


def test_appointments_proposal_confirmation_conflicts_and_reschedule(client, auth, ids):
    first = create_work(client, auth, ids)
    second = create_work(client, auth, ids)
    queue = assert_ok(
        client.get("/api/interventions?action=to_schedule", headers=auth["admin"])
    )
    assert first["id"] in [row["id"] for row in queue["items"]]
    start = (now() + timedelta(days=2)).replace(
        hour=9, minute=0, second=0, microsecond=0, tzinfo=timezone.utc
    )
    payload = dict(
        start=start.isoformat(),
        end=(start + timedelta(hours=1)).isoformat(),
        technician_id=ids["user"]["amine"],
        access_instructions="Sonner à l’interphone du logement.",
        client_availability="Le matin uniquement",
    )
    proposed = assert_ok(
        client.post(
            f'/api/interventions/{first["id"]}/appointment',
            headers=auth["admin"],
            json=payload,
        )
    )
    assert proposed["appointment_status"] == "proposed"
    assert (
        client.post(
            f'/api/interventions/{second["id"]}/appointment',
            headers=auth["admin"],
            json=payload,
        ).status_code
        == 409
    )
    assert client.post(
        f'/api/interventions/{first["id"]}/appointment-reply', headers=auth["other"]
    ).status_code in {404, 422}
    confirmed = assert_ok(
        client.post(
            f'/api/interventions/{first["id"]}/appointment-reply',
            headers=auth["client"],
            json={"decision": "confirm"},
        )
    )
    assert confirmed["appointment_status"] == "confirmed"
    shifted = {
        **payload,
        "start": (start + timedelta(hours=2)).isoformat(),
        "end": (start + timedelta(hours=3)).isoformat(),
    }
    assert (
        client.post(
            f'/api/interventions/{first["id"]}/appointment',
            headers=auth["admin"],
            json=shifted,
        ).status_code
        == 422
    )
    moved = assert_ok(
        client.post(
            f'/api/interventions/{first["id"]}/appointment',
            headers=auth["admin"],
            json={
                **shifted,
                "reason": "Report demandé pour permettre l’accès au logement.",
            },
        )
    )
    assert moved["appointment_status"] == "proposed"
    assert (
        len(
            [
                e
                for e in moved["events"]
                if e["action"] in {"Rendez-vous proposé", "Rendez-vous reporté"}
            ]
        )
        == 2
    )
    changed = assert_ok(
        client.post(
            f'/api/interventions/{first["id"]}/appointment-reply',
            headers=auth["client"],
            json={
                "decision": "request_change",
                "reason": "Je ne suis plus disponible à cette heure.",
            },
        )
    )
    assert changed["appointment_status"] == "change_requested"
    past = start - timedelta(days=4)
    assert_ok(
        client.post(
            f'/api/interventions/{second["id"]}/appointment',
            headers=auth["admin"],
            json={
                **payload,
                "start": past.isoformat(),
                "end": (past + timedelta(hours=1)).isoformat(),
            },
        )
    )
    center = assert_ok(client.get("/api/action-center", headers=auth["client"]))
    appointments = [row["id"] for row in center["appointments"]]
    assert first["id"] in appointments and second["id"] not in appointments


def test_wait_requires_explanation_next_actor_action_and_followup(client, auth, ids):
    work = create_work(client, auth, ids)
    assert (
        client.post(
            f'/api/interventions/{work["id"]}/progress',
            headers=auth["tech"],
            json={"status": "on_hold"},
        ).status_code
        == 422
    )
    held = assert_ok(
        client.post(
            f'/api/interventions/{work["id"]}/hold',
            headers=auth["tech"],
            json=dict(
                hold_reason="missing_material",
                hold_explanation="Le joint de remplacement doit être réceptionné.",
                next_actor_id=ids["user"]["amine"],
                next_action="Vérifier la livraison et proposer un nouveau rendez-vous.",
                follow_up_at=(now() + timedelta(days=2))
                .replace(tzinfo=timezone.utc)
                .isoformat(),
            ),
        )
    )
    assert held["status"] == "on_hold"
    visible = assert_ok(
        client.get(f'/api/interventions/{work["id"]}', headers=auth["client"])
    )
    assert (
        visible["next_actor_name"] == "Amine Idrissi"
        and visible["follow_up_at"]
        and visible["hold_explanation"]
    )
    resumed = assert_ok(
        client.post(
            f'/api/interventions/{work["id"]}/resume',
            headers=auth["tech"],
            json={"reason": "Le joint a été réceptionné ; les travaux reprennent."},
        )
    )
    assert (
        resumed["status"] == "in_progress"
        and not resumed["hold_explanation"]
        and not resumed["next_action"]
        and resumed["follow_up_at"] is None
    )
    assert any(e["action"] == "Mise en attente expliquée" for e in resumed["events"])


def test_internal_notes_files_and_notifications_never_leak_to_client(client, auth, ids):
    ident = ids["intervention"]["INT-2026-0001"]
    before = assert_ok(client.get("/api/notifications", headers=auth["client"]))[
        "total"
    ]
    comment = assert_ok(
        client.post(
            f"/api/interventions/{ident}/comments",
            headers=auth["admin"],
            json={"body": "CONFIDENTIEL-UNIQUE-STAFF", "visibility": "internal"},
        ),
        201,
    )
    assert (
        client.post(
            f"/api/interventions/{ident}/comments",
            headers=auth["client"],
            json={"body": "Tentative interne", "visibility": "internal"},
        ).status_code
        == 403
    )
    photo = assert_ok(
        client.post(
            "/api/attachments",
            headers=auth["tech"],
            data={
                "resource_type": "interventions",
                "resource_id": ident,
                "comment_id": comment["id"],
                "visibility": "public",
            },
            files={"file": ("interne.png", image_file(), "image/png")},
        ),
        201,
    )
    assert photo["visibility"] == "internal"
    assert (
        client.get(
            f'/api/attachments/{photo["id"]}', headers=auth["client"]
        ).status_code
        == 404
    )
    assert_ok(client.get(f"/api/interventions/{ident}", headers=auth["tech"]))
    detail = assert_ok(
        client.get(f"/api/interventions/{ident}", headers=auth["client"])
    )
    assert all(c["body"] != "CONFIDENTIEL-UNIQUE-STAFF" for c in detail["comments"])
    assert all(a["id"] != photo["id"] for a in detail["attachments"])
    assert (
        assert_ok(client.get("/api/notifications", headers=auth["client"]))["total"]
        == before
    )
    assert (
        client.patch(
            f'/api/attachments/{photo["id"]}/report-selection?selected=true',
            headers=auth["admin"],
        ).status_code
        == 422
    )


def test_priority_change_requires_internal_justification(client, auth, ids):
    work = create_work(client, auth, ids, priority="medium")
    payload = {
        k: work[k]
        for k in (
            "title",
            "building_id",
            "apartment_id",
            "location",
            "ticket_id",
            "anomaly_id",
            "technician_id",
            "description",
            "priority",
            "scheduled_date",
            "zone_id",
        )
    }
    payload["priority"] = "high"
    assert (
        client.patch(
            f'/api/interventions/{work["id"]}', headers=auth["admin"], json=payload
        ).status_code
        == 422
    )
    updated = assert_ok(
        client.patch(
            f'/api/interventions/{work["id"]}',
            headers=auth["admin"],
            json={
                **payload,
                "priority_reason": "Prise en charge accélérée après vérification du risque.",
            },
        )
    )
    assert updated["priority"] == "high" and any(
        e["action"] == "Priorité modifiée" for e in updated["events"]
    )
    visible = assert_ok(
        client.get(f'/api/interventions/{work["id"]}', headers=auth["client"])
    )
    assert not any(e["action"] == "Priorité modifiée" for e in visible["events"])


def test_report_versions_are_immutable_and_purchase_scoped(client, auth, ids):
    ins = inspection(client, auth, ids)
    photo = assert_ok(
        client.post(
            "/api/attachments",
            headers=auth["tech"],
            data={"resource_type": "inspections", "resource_id": ins["id"]},
            files={"file": ("originale.png", image_file(), "image/png")},
        ),
        201,
    )
    assert_ok(
        client.patch(
            f'/api/attachments/{photo["id"]}/report-selection?selected=true',
            headers=auth["admin"],
        )
    )
    first = publish(client, auth, ins["id"])
    original = text_pdf(
        client.get(f'/api/reports/{first["id"]}/pdf', headers=auth["client"])
    )
    assert_ok(
        client.post(f'/api/inspections/{ins["id"]}/unpublish', headers=auth["admin"])
    )
    assert_ok(
        client.post(
            f'/api/inspections/{ins["id"]}/review',
            headers=auth["admin"],
            json={
                "decision": "request_changes",
                "reason": "Correction documentée des observations initiales.",
            },
        )
    )
    assert_ok(client.delete(f'/api/attachments/{photo["id"]}', headers=auth["admin"]))
    assert_ok(
        client.post(
            f'/api/inspections/{ins["id"]}/work',
            headers=auth["tech"],
            json={
                "observations": "NOUVELLES OBSERVATIONS V2",
                "conclusion": "Conclusion corrigée et validée.",
                "status": "completed",
                "completed_date": str(date.today()),
            },
        )
    )
    second = publish(client, auth, ins["id"])
    assert second["version"] == 2 and second["id"] != first["id"]
    assert "NOUVELLES OBSERVATIONS V2" not in text_pdf(
        client.get(f'/api/reports/{first["id"]}/pdf', headers=auth["client"])
    )
    assert "originale.png" in original and "originale.png" in text_pdf(
        client.get(f'/api/reports/{first["id"]}/pdf', headers=auth["client"])
    )
    assert "NOUVELLES OBSERVATIONS V2" in text_pdf(
        client.get(f'/api/reports/{second["id"]}/pdf', headers=auth["client"])
    )
    assert_ok(
        client.post(
            "/api/purchases",
            headers=auth["admin"],
            json={
                "apartment_id": ids["apt"]["A-101"],
                "client_id": ids["user"]["omar"],
                "reference": "TRANSFER-V2-IMMUTABLE",
                "purchase_date": str(date.today()),
                "transfer": True,
            },
        ),
        201,
    )
    buyer = assert_ok(
        client.post(
            "/api/auth/login",
            json={"email": "omar@residia.demo", "password": "DemoResidia2026!"},
        )
    )
    for headers in (
        auth["client"],
        {"Authorization": "Bearer " + buyer["access_token"]},
    ):
        assert (
            client.get(f'/api/reports/{first["id"]}/pdf', headers=headers).status_code
            == 404
        )
    assert (
        client.get(f'/api/reports/{first["id"]}/pdf', headers=auth["admin"]).status_code
        == 200
    )


def test_structured_address_coordinates_and_zone_reference(client, auth, ids):
    base = {
        "name": "Résidence géographique",
        "address": "Adresse connue uniquement",
        "address_line": "12 rue Exemple",
        "city": "Casablanca",
        "country": "Maroc",
    }
    assert (
        client.post(
            "/api/residences",
            headers=auth["admin"],
            json={**base, "latitude": 91, "longitude": 10},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/residences", headers=auth["admin"], json={**base, "latitude": 33}
        ).status_code
        == 422
    )
    residence = assert_ok(
        client.post("/api/residences", headers=auth["admin"], json=base), 201
    )
    assert (
        residence["latitude"] is None
        and residence["longitude"] is None
        and residence["city"] == "Casablanca"
    )
    z = zone(client, auth)
    modified = assert_ok(
        client.patch(
            f'/api/zones/{z["id"]}',
            headers=auth["admin"],
            json={
                "building_id": z["building_id"],
                "name": "Toiture principale renommée",
                "kind": "roof",
            },
        )
    )
    assert modified["reference"] == z["reference"]


def test_common_resolution_keeps_individual_feedback_private(client, auth, ids):
    recipients = [ids["apt"]["A-101"], ids["apt"]["A-202"]]
    ins = inspection(client, auth, ids, recipients=recipients)
    anomaly = assert_ok(
        client.post(
            "/api/anomalies",
            headers=auth["tech"],
            json={
                "inspection_id": ins["id"],
                "title": "Joint de toiture commun à contrôler",
                "category": "humidity",
                "description": "Un joint commun nécessite une vérification.",
                "location": "Toiture commune",
                "zone_id": ins["zone_id"],
                "apartment_ids": [],
                "recipient_apartment_ids": recipients,
            },
        ),
        201,
    )
    publish(client, auth, ins["id"])
    path = f'/api/anomalies/{anomaly["id"]}'
    assert_ok(
        client.post(
            path + "/triage",
            headers=auth["admin"],
            json={"assignee_id": ids["user"]["nora"]},
        )
    )
    assert_ok(client.get(path, headers=auth["other_tech"]))
    assert_ok(
        client.post(
            path + "/resolution",
            headers=auth["admin"],
            json={
                "decision": "request_confirmation",
                "reason": "Contrôle administratif effectué ; avis des résidents demandé.",
            },
        )
    )
    confirmed = assert_ok(
        client.post(
            path + "/resolution", headers=auth["client"], json={"decision": "confirm"}
        )
    )
    assert (
        confirmed["resolution_status"] == "awaiting_confirmation"
        and confirmed["status"] != "resolved"
    )
    assert (
        client.post(
            path + "/resolution",
            headers=auth["admin"],
            json={
                "decision": "resolve",
                "reason": "Une seule confirmation a été reçue pour le moment.",
            },
        ).status_code
        == 409
    )
    private_reason = "RETOUR-PRIVE-MEHDI : l’humidité persiste près de ma porte."
    assert_ok(
        client.post(
            path + "/resolution",
            headers=auth["other"],
            json={"decision": "persists", "reason": private_reason},
        )
    )
    own_view = assert_ok(client.get(path, headers=auth["client"]))
    assert private_reason not in str(own_view)
    admin_view = assert_ok(client.get(path, headers=auth["admin"]))
    assert private_reason in str(admin_view)


def test_dashboard_filters_open_the_same_action_queues(client, auth, ids):
    center = assert_ok(client.get("/api/action-center", headers=auth["admin"]))
    for card in center["cards"]:
        response = assert_ok(
            client.get(
                "/api" + card["href"].removeprefix("/app"), headers=auth["admin"]
            )
        )
        assert response["total"] == card["count"], card
    tech = assert_ok(client.get("/api/action-center", headers=auth["tech"]))
    assert any(i["reference"] == "INS-DEMO-TECH-V2" for i in tech["inspections"])


def test_email_failure_outbox_redaction_and_retry(client, auth, monkeypatch, caplog):
    from app.config import settings

    monkeypatch.setattr(settings, "smtp_host", "local-test-smtp")
    monkeypatch.setattr(settings, "smtp_starttls", False)
    with patch(
        "app.mail_queue.smtplib.SMTP", side_effect=OSError("PRIVATE-SMTP-CONTENT")
    ):
        assert_ok(
            client.post(
                "/api/users",
                headers=auth["admin"],
                json={
                    "name": "Client File Email",
                    "email": "outbox@example.com",
                    "role": "client",
                },
            ),
            201,
        )
    jobs = assert_ok(client.get("/api/email-deliveries", headers=auth["admin"]))[
        "items"
    ]
    job = next(j for j in jobs if j["email"] == "outbox@example.com")
    assert (
        job["status"] == "failed"
        and job["attempts"] == 1
        and "encrypted_link" not in job
    )
    assert "PRIVATE-SMTP-CONTENT" not in caplog.text
    assert (
        client.get("/api/email-deliveries", headers=auth["client"]).status_code == 403
    )
    with SessionLocal() as db:
        stored = db.get(EmailDelivery, job["id"])
        assert (
            "token=" not in stored.encrypted_link
            and "http" not in stored.encrypted_link
        )

    class SMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def send_message(self, message):
            assert "token=" in message.get_content()
            return {}

    with patch("app.mail_queue.smtplib.SMTP", SMTP):
        sent = assert_ok(
            client.post(
                f'/api/email-deliveries/{job["id"]}/retry', headers=auth["admin"]
            )
        )
    assert sent["status"] == "sent" and sent["sent_at"] and sent["attempts"] == 2


def test_accepted_reopen_creates_new_work_and_blocks_cross_origin_duplicates(
    client, auth, ids
):
    ident = ids["intervention"]["INT-2026-0002"]
    close(client, auth, ident)
    assert_ok(
        client.post(
            f'/api/tickets/{ids["ticket"]}/resolution',
            headers=auth["admin"],
            json={
                "decision": "resolve",
                "reason": "Résultat contrôlé avant une nouvelle réclamation.",
            },
        )
    )
    request = assert_ok(
        client.post(
            f"/api/interventions/{ident}/reopen",
            headers=auth["client"],
            json={"reason": "La fuite a repris après la fermeture des travaux."},
        ),
        201,
    )
    assert (
        client.post(
            f'/api/tickets/{ids["ticket"]}/reopen',
            headers=auth["client"],
            json={"reason": "La même fuite persiste sur le même dossier."},
        ).status_code
        == 409
    )
    assert_ok(
        client.post(
            f'/api/reopens/{request["id"]}/decision',
            headers=auth["admin"],
            json={
                "status": "accepted",
                "reason": "Une nouvelle visite de maintenance est nécessaire.",
            },
        )
    )
    new_work = create_work(
        client, auth, ids, ticket_id=ids["ticket"], reopen_request_id=request["id"]
    )
    assert new_work["id"] != ident
    assert (
        assert_ok(client.get(f"/api/interventions/{ident}", headers=auth["client"]))[
            "status"
        ]
        == "closed"
    )
    assert (
        assert_ok(client.get(f'/api/tickets/{ids["ticket"]}', headers=auth["client"]))[
            "status"
        ]
        == "resolved"
    )


def test_reopen_followup_denied_after_property_transfer(client, auth, ids):
    ident = ids["intervention"]["INT-2026-0005"]
    request = assert_ok(
        client.post(
            f"/api/interventions/{ident}/reopen",
            headers=auth["client"],
            json={"reason": "Une nouvelle infiltration nécessite un examen."},
        ),
        201,
    )
    assert_ok(
        client.post(
            f'/api/reopens/{request["id"]}/decision',
            headers=auth["admin"],
            json={
                "status": "accepted",
                "reason": "Une visite complémentaire sera organisée.",
            },
        )
    )
    assert_ok(
        client.post(
            "/api/purchases",
            headers=auth["admin"],
            json={
                "apartment_id": ids["apt"]["B-101"],
                "client_id": ids["user"]["mehdi"],
                "reference": "TRANSFER-REOPEN-V2",
                "purchase_date": str(date.today()),
                "transfer": True,
            },
        ),
        201,
    )
    assert (
        client.get(f'/api/reopens/{request["id"]}', headers=auth["client"]).status_code
        == 404
    )
    response = client.post(
        "/api/interventions",
        headers=auth["admin"],
        json={
            "title": "Suite de reprise ancienne",
            "building_id": 2,
            "apartment_id": ids["apt"]["B-101"],
            "description": "Travaux sur une reprise devenue historique.",
            "reopen_request_id": request["id"],
        },
    )
    # Refused in every case: independent creation is closed (410) since gg0108.
    assert response.status_code in (409, 410), response.text


def test_error_logs_exclude_private_contents(client, auth, ids, caplog):
    with patch(
        "app.api.build_pdf",
        side_effect=ValueError("NOTE-PRIVEE-QUI-NE-DOIT-PAS-ETRE-LOGGEE"),
    ):
        response = client.get(
            f'/api/reports/{ids["report"]}/pdf', headers=auth["admin"]
        )
    assert response.status_code == 500 and "Référence" in response.json()["detail"]
    assert "NOTE-PRIVEE-QUI-NE-DOIT-PAS-ETRE-LOGGEE" not in caplog.text


def test_technician_day_uses_casablanca_midnight(client, auth, ids, monkeypatch):
    from app import business
    from datetime import datetime

    monkeypatch.setenv("TZ", "Africa/Casablanca")
    monkeypatch.setattr(business, "now", lambda: datetime(2026, 6, 2, 0, 30))
    work = create_work(client, auth, ids)
    assert_ok(
        client.post(
            f'/api/interventions/{work["id"]}/appointment',
            headers=auth["admin"],
            json={
                "start": "2026-06-01T23:30:00Z",
                "end": "2026-06-02T00:00:00Z",
                "technician_id": ids["user"]["amine"],
            },
        )
    )
    today = assert_ok(
        client.get("/api/interventions?action=today", headers=auth["tech"])
    )
    assert work["id"] in [row["id"] for row in today["items"]]
    monkeypatch.setattr(business, "now", lambda: datetime(2026, 11, 2, 0, 30))
    assert business.today_bounds()[0] == datetime(2026, 11, 2)
