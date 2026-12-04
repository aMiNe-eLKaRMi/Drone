from datetime import date, timedelta
from io import BytesIO
from urllib.parse import parse_qs, urlparse
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import func, select
from app.database import SessionLocal, engine
from app.models import ActionToken, Anomaly, Apartment, AuthSession, Purchase, User, now


def assert_ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def image_file():
    stream = BytesIO()
    Image.new("RGB", (24, 24), "green").save(stream, format="PNG")
    return stream.getvalue()


def test_purchase_activation_reuse_and_multiple_apartments(client, auth, ids):
    data = assert_ok(
        client.post(
            "/api/purchases",
            headers=auth["admin"],
            json={
                "apartment_id": ids["apt"]["D-202"],
                "client_email": "nouveau@example.com",
                "client_name": "Nouveau Client",
                "reference": "ACT-NEW-01",
                "purchase_date": str(date.today()),
            },
        ),
        201,
    )
    assert data["activation_link"]
    token = parse_qs(urlparse(data["activation_link"]).query)["token"][0]
    password = "MonMotDePasse2026!"
    assert_ok(
        client.post("/api/auth/activate", json={"token": token, "password": password})
    )
    assert (
        client.post(
            "/api/auth/activate", json={"token": token, "password": password}
        ).status_code
        == 400
    )
    login = assert_ok(
        client.post(
            "/api/auth/login",
            json={"email": "NOUVEAU@example.com", "password": password},
        )
    )
    h = {"Authorization": "Bearer " + login["access_token"]}
    assert len(assert_ok(client.get("/api/apartments", headers=h))["items"]) == 1
    assert_ok(
        client.post(
            "/api/purchases",
            headers=auth["admin"],
            json={
                "apartment_id": ids["apt"]["D-303"],
                "client_email": "NOUVEAU@example.com",
                "client_name": "Ne pas dupliquer",
                "reference": "ACT-NEW-02",
                "purchase_date": str(date.today()),
            },
        ),
        201,
    )
    assert len(assert_ok(client.get("/api/apartments", headers=h))["items"]) == 2
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(User)
                .where(User.email == "nouveau@example.com")
            )
            == 1
        )
        assert db.scalar(
            select(User).where(User.email == "nouveau@example.com")
        ).password_hash.startswith("$argon2")


def test_client_creation_uniqueness_and_expired_invitation(client, auth):
    user = assert_ok(
        client.post(
            "/api/users",
            headers=auth["admin"],
            json={"name": "Test Client", "email": "test@example.com", "role": "client"},
        ),
        201,
    )
    assert "password_hash" not in user
    assert (
        client.post(
            "/api/users",
            headers=auth["admin"],
            json={"name": "Doublon", "email": "TEST@example.com", "role": "client"},
        ).status_code
        == 409
    )
    token = parse_qs(urlparse(user["activation_link"]).query)["token"][0]
    with SessionLocal() as db:
        action = db.scalar(select(ActionToken).where(ActionToken.user_id == user["id"]))
        action.expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert (
        client.post(
            "/api/auth/activate",
            json={"token": token, "password": "MonMotDePasse2026!"},
        ).status_code
        == 400
    )
    assert (
        client.get("/api/auth/development-links", headers=auth["client"]).status_code
        == 403
    )


def test_client_isolation_and_backend_role_authorization(client, auth, ids):
    own = assert_ok(client.get("/api/apartments", headers=auth["client"]))
    assert {r["reference"] for r in own["items"]} == {"A-101", "B-101", "C-404"}
    assert (
        client.get(
            f'/api/apartments/{ids["apt"]["A-202"]}', headers=auth["client"]
        ).status_code
        == 404
    )
    assert (
        client.get(f'/api/tickets/{ids["ticket"]}', headers=auth["other"]).status_code
        == 404
    )
    assert client.get("/api/users", headers=auth["client"]).status_code == 403
    assert client.get("/api/audit", headers=auth["client"]).status_code == 403
    assert (
        client.post(
            "/api/residences",
            headers=auth["client"],
            json={"name": "Refusé", "address": "Adresse test"},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f'/api/apartments/{ids["apt"]["A-101"]}', headers=auth["client"]
        ).status_code
        == 403
    )
    assert client.get("/api/apartments").status_code == 401
    assert (
        assert_ok(client.get("/api/dashboard", headers=auth["client"]))["metrics"][
            "apartments"
        ]
        == 3
    )


def test_manual_inspection_anomaly_publication_and_filtered_pdf(client, auth, ids):
    payload = {
        "title": "Inspection manuelle de la façade",
        "building_id": ids["building"],
        "target_type": "facade",
        "zone_id": ids["zone"],
        "apartment_ids": [ids["apt"]["A-101"], ids["apt"]["A-202"]],
        "responsible_id": ids["user"]["admin"],
        "scheduled_date": str(date.today()),
        "completed_date": str(date.today()),
        "status": "completed",
        "observations": "Visite manuelle sur site.",
        "conclusion": "Réaliser les reprises localisées.",
    }
    inspection = assert_ok(
        client.post("/api/inspections", headers=auth["admin"], json=payload), 201
    )
    assert inspection["source"] == "manual"
    assert (
        client.get(
            f'/api/inspections/{inspection["id"]}', headers=auth["client"]
        ).status_code
        == 404
    )
    for title, apt in (
        ("DefautVisibleYasmine", "A-101"),
        ("DefautPriveMehdi", "A-202"),
    ):
        anomaly = assert_ok(
            client.post(
                "/api/anomalies",
                headers=auth["admin"],
                json={
                    "inspection_id": inspection["id"],
                    "title": title,
                    "category": "crack",
                    "description": "Fissure observée manuellement.",
                    "severity": "high",
                    "location": "Mur nord",
                    "apartment_ids": [ids["apt"][apt]],
                },
            ),
            201,
        )
    assert_ok(
        client.post(
            f'/api/inspections/{inspection["id"]}/submit', headers=auth["admin"]
        )
    )
    assert_ok(
        client.post(
            f'/api/inspections/{inspection["id"]}/review',
            headers=auth["admin"],
            json={"decision": "approve"},
        )
    )
    report = assert_ok(
        client.post(
            f'/api/inspections/{inspection["id"]}/publish', headers=auth["admin"]
        )
    )
    visible = assert_ok(
        client.get(f'/api/inspections/{inspection["id"]}', headers=auth["client"])
    )
    assert len(visible["anomalies"]) == 1
    assert visible["apartment_ids"] == [ids["apt"]["A-101"]]
    pdf = client.get(f'/api/reports/{report["id"]}/pdf', headers=auth["client"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    pdf_text = " ".join(
        page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages
    )
    assert "DefautVisibleYasmine" in pdf_text and "DefautPriveMehdi" not in pdf_text
    assert (
        client.patch(
            f'/api/inspections/{inspection["id"]}', headers=auth["admin"], json=payload
        ).status_code
        == 409
    )
    assert_ok(
        client.post(
            f'/api/inspections/{inspection["id"]}/unpublish', headers=auth["admin"]
        )
    )
    assert (
        client.get(
            f'/api/reports/{report["id"]}/pdf', headers=auth["client"]
        ).status_code
        == 404
    )


def test_facade_requires_explicit_valid_apartments(client, auth, ids):
    inspection = ids["inspection"]["INS-2026-0005"]
    payload = {
        "inspection_id": inspection,
        "title": "Défaut test",
        "category": "humidity",
        "description": "Une observation précise.",
        "severity": "medium",
        "location": "Balcon",
        "apartment_ids": [],
    }
    assert (
        client.post("/api/anomalies", headers=auth["admin"], json=payload).status_code
        == 422
    )
    payload["apartment_ids"] = [ids["apt"]["B-101"]]
    assert (
        client.post("/api/anomalies", headers=auth["admin"], json=payload).status_code
        == 422
    )
    payload["apartment_ids"] = [ids["apt"]["A-101"]]
    assert (
        client.post("/api/anomalies", headers=auth["admin"], json=payload).status_code
        == 422
    )


def test_ticket_assignment_technician_completion_and_admin_closure(client, auth, ids):
    ticket = assert_ok(
        client.post(
            "/api/tickets",
            headers=auth["client"],
            json={
                "apartment_id": ids["apt"]["A-101"],
                "title": "Nouveau problème de robinet",
                "category": "humidity",
                "description": "Une fuite persiste sous le robinet de cuisine.",
                "availability": "Après 17 h",
            },
        ),
        201,
    )
    assert (
        client.post(
            "/api/tickets",
            headers=auth["client"],
            json={
                "apartment_id": ids["apt"]["A-202"],
                "title": "Accès interdit",
                "category": "other",
                "description": "Tentative sur un autre appartement",
            },
        ).status_code
        == 404
    )
    intervention = assert_ok(
        client.post(
            "/api/interventions",
            headers=auth["admin"],
            json={
                "title": "Réparer le robinet",
                "building_id": ids["building"],
                "apartment_id": ids["apt"]["A-101"],
                "ticket_id": ticket["id"],
                "technician_id": ids["user"]["amine"],
                "description": "Réparer et vérifier le raccord de plomberie.",
                "scheduled_date": str(date.today()),
                "priority": "high",
            },
        ),
        201,
    )
    iid = intervention["id"]
    assert intervention["status"] == "planned"
    assert (
        client.get(f"/api/interventions/{iid}", headers=auth["other_tech"]).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/interventions/{iid}/progress",
            headers=auth["client"],
            json={"status": "in_progress"},
        ).status_code
        == 403
    )
    assert_ok(
        client.post(
            f"/api/interventions/{iid}/progress",
            headers=auth["tech"],
            json={"status": "in_progress"},
        )
    )
    assert (
        client.post(
            f"/api/interventions/{iid}/progress",
            headers=auth["tech"],
            json={"status": "completed", "completion_report": "court"},
        ).status_code
        == 422
    )
    result = assert_ok(
        client.post(
            f"/api/interventions/{iid}/progress",
            headers=auth["tech"],
            json={
                "status": "completed",
                "completion_report": "Raccord remplacé et test d’étanchéité réussi.",
            },
        )
    )
    assert result["finished_at"] and len(result["history"]) == 3
    assert (
        client.post(
            f"/api/interventions/{iid}/progress",
            headers=auth["tech"],
            json={"status": "closed"},
        ).status_code
        == 403
    )
    result = assert_ok(
        client.post(
            f"/api/interventions/{iid}/progress",
            headers=auth["admin"],
            json={"status": "closed"},
        )
    )
    assert result["status"] == "closed"
    assert (
        assert_ok(client.get(f'/api/tickets/{ticket["id"]}', headers=auth["client"]))[
            "status"
        ]
        == "in_progress"
    )
    assert_ok(
        client.post(
            f'/api/tickets/{ticket["id"]}/resolution',
            headers=auth["admin"],
            json={
                "decision": "request_confirmation",
                "reason": "Travaux contrôlés ; résultat à confirmer par le client.",
            },
        )
    )
    assert_ok(
        client.post(
            f'/api/tickets/{ticket["id"]}/resolution',
            headers=auth["client"],
            json={"decision": "confirm"},
        )
    )
    assert (
        assert_ok(client.get("/api/notifications", headers=auth["client"]))["total"] > 0
    )


def test_comments_and_notifications_are_resource_scoped(client, auth, ids):
    ticket = ids["ticket"]
    assert_ok(
        client.post(
            f"/api/tickets/{ticket}/comments",
            headers=auth["client"],
            json={"body": "Je suis disponible demain."},
        ),
        201,
    )
    assert_ok(
        client.post(
            f"/api/tickets/{ticket}/comments",
            headers=auth["admin"],
            json={"body": "Merci, nous préparons la visite."},
        ),
        201,
    )
    assert (
        client.post(
            f"/api/tickets/{ticket}/comments",
            headers=auth["other"],
            json={"body": "Intrusion"},
        ).status_code
        == 404
    )
    detail = assert_ok(client.get(f"/api/tickets/{ticket}", headers=auth["client"]))
    assert len(detail["comments"]) == 2
    notification = assert_ok(client.get("/api/notifications", headers=auth["client"]))[
        "items"
    ][0]
    assert (
        client.post(
            f'/api/notifications/{notification["id"]}/read', headers=auth["other"]
        ).status_code
        == 404
    )
    assert_ok(client.post("/api/notifications/read-all", headers=auth["client"]))
    assert all(
        n["read_at"]
        for n in assert_ok(client.get("/api/notifications", headers=auth["client"]))[
            "items"
        ]
    )


def test_files_private_validated_and_photo_selection(client, auth, ids):
    uploaded = assert_ok(
        client.post(
            "/api/attachments",
            headers=auth["client"],
            data={"resource_type": "tickets", "resource_id": ids["ticket"]},
            files={"file": ("photo.png", image_file(), "image/png")},
        ),
        201,
    )
    fid = uploaded["id"]
    assert uploaded["content_type"] == "image/jpeg"
    assert client.get(f"/api/attachments/{fid}").status_code == 401
    assert (
        client.get(f"/api/attachments/{fid}", headers=auth["other"]).status_code == 404
    )
    assert client.get(
        f"/api/attachments/{fid}", headers=auth["client"]
    ).content.startswith(b"\xff\xd8")
    assert (
        client.patch(
            f"/api/attachments/{fid}/report-selection?selected=true",
            headers=auth["client"],
        ).status_code
        == 403
    )
    bad = client.post(
        "/api/attachments",
        headers=auth["client"],
        data={"resource_type": "tickets", "resource_id": ids["ticket"]},
        files={"file": ("script.png", b"<script>alert(1)</script>", "image/png")},
    )
    assert bad.status_code == 422
    assert (
        client.post(
            "/api/attachments",
            headers=auth["client"],
            data={
                "resource_type": "tickets",
                "resource_id": ids["ticket"],
                "include_in_report": "true",
            },
            files={"file": ("p.png", image_file(), "image/png")},
        ).status_code
        == 403
    )
    assert_ok(client.delete(f"/api/attachments/{fid}", headers=auth["client"]))
    assert (
        client.get(f"/api/attachments/{fid}", headers=auth["admin"]).status_code == 404
    )


def test_transfer_revokes_old_owner_including_files_reports_notifications(
    client, auth, ids
):
    fid = assert_ok(
        client.post(
            "/api/attachments",
            headers=auth["client"],
            data={"resource_type": "tickets", "resource_id": ids["ticket"]},
            files={"file": ("avant.png", image_file(), "image/png")},
        ),
        201,
    )["id"]
    aid = ids["apt"]["A-101"]
    assert (
        client.get(
            f'/api/reports/{ids["report"]}/pdf', headers=auth["client"]
        ).status_code
        == 200
    )
    purchase = {
        "client_id": ids["user"]["mehdi"],
        "apartment_id": aid,
        "reference": "TRANSFER-01",
        "purchase_date": str(date.today()),
    }
    assert (
        client.post("/api/purchases", headers=auth["admin"], json=purchase).status_code
        == 409
    )
    assert_ok(
        client.post(
            "/api/purchases", headers=auth["admin"], json={**purchase, "transfer": True}
        ),
        201,
    )
    for url in (
        f"/api/apartments/{aid}",
        f'/api/tickets/{ids["ticket"]}',
        f"/api/attachments/{fid}",
        f'/api/reports/{ids["report"]}/pdf',
    ):
        assert client.get(url, headers=auth["client"]).status_code == 404, url
    assert (
        client.get(f'/api/tickets/{ids["ticket"]}', headers=auth["other"]).status_code
        == 404
    )
    assert_ok(client.get(f"/api/apartments/{aid}", headers=auth["other"]))
    assert all(
        n["apartment_id"] != aid
        for n in assert_ok(client.get("/api/notifications", headers=auth["client"]))[
            "items"
        ]
    )
    with SessionLocal() as db:
        rows = list(db.scalars(select(Purchase).where(Purchase.apartment_id == aid)))
        assert len(rows) == 2 and sum(p.ended_at is None for p in rows) == 1


def test_reset_revokes_sessions_and_tokens_are_single_use(client, auth, ids):
    assert_ok(
        client.post("/api/auth/reset-request", json={"email": "yasmine@residia.demo"})
    )
    links = assert_ok(client.get("/api/auth/development-links", headers=auth["admin"]))
    link = next(l for l in links if l["email"] == "yasmine@residia.demo")
    token = parse_qs(urlparse(link["link"]).query)["token"][0]
    assert_ok(
        client.post(
            "/api/auth/reset",
            json={"token": token, "password": "NouveauMotDePasse2026!"},
        )
    )
    assert client.get("/api/auth/me", headers=auth["client"]).status_code == 401
    assert (
        client.post(
            "/api/auth/reset",
            json={"token": token, "password": "NouveauMotDePasse2026!"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "yasmine@residia.demo", "password": "DemoResidia2026!"},
        ).status_code
        == 401
    )
    assert_ok(
        client.post(
            "/api/auth/login",
            json={
                "email": "yasmine@residia.demo",
                "password": "NouveauMotDePasse2026!",
            },
        )
    )


def test_deactivation_logout_and_profile_permissions(client, auth, ids):
    assert_ok(
        client.patch(
            "/api/auth/me",
            headers=auth["client"],
            json={"name": "Yasmine Test", "phone": "0600000000"},
        )
    )
    assert (
        client.patch(
            "/api/auth/me",
            headers=auth["client"],
            json={"name": "Yasmine Test", "phone": "", "role": "admin"},
        ).status_code
        == 422
    )
    assert_ok(
        client.patch(
            f'/api/users/{ids["user"]["yasmine"]}',
            headers=auth["admin"],
            json={"name": "Yasmine Test", "phone": "", "active": False},
        )
    )
    assert client.get("/api/auth/me", headers=auth["client"]).status_code == 401
    assert_ok(client.post("/api/auth/logout", headers=auth["tech"]))
    assert client.get("/api/auth/me", headers=auth["tech"]).status_code == 401


def test_database_persistence_across_connection_restart_and_seed_idempotence(
    client, auth, ids
):
    created = assert_ok(
        client.post(
            "/api/residences",
            headers=auth["admin"],
            json={
                "name": "Résidence Persistante",
                "address": "Adresse de vérification Casablanca",
            },
        ),
        201,
    )
    engine.dispose()
    assert (
        assert_ok(
            client.get(f'/api/residences/{created["id"]}', headers=auth["admin"])
        )["name"]
        == "Résidence Persistante"
    )
    from app.seed import seed

    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(User))
        assert seed(db) is False
        assert db.scalar(select(func.count()).select_from(User)) == before


def test_crud_validation_pagination_and_preserved_history(client, auth, ids):
    page = assert_ok(
        client.get("/api/apartments?page_size=3&page=2", headers=auth["admin"])
    )
    assert page["total"] == 16 and len(page["items"]) == 3
    search = assert_ok(client.get("/api/apartments?q=A-101", headers=auth["admin"]))
    assert search["total"] == 1
    assert (
        assert_ok(client.get("/api/reports?q=Contrôle", headers=auth["admin"]))["total"]
        == 1
    )
    assert (
        assert_ok(client.get("/api/reports?q=Introuvable-XYZ", headers=auth["admin"]))[
            "total"
        ]
        == 0
    )
    assert (
        client.get("/api/apartments?page_size=500", headers=auth["admin"]).status_code
        == 422
    )
    assert (
        client.post(
            "/api/apartments",
            headers=auth["admin"],
            json={
                "reference": "BAD",
                "building_id": ids["building"],
                "surface": -2,
                "rooms": 0,
            },
        ).status_code
        == 422
    )
    assert (
        client.delete(
            f'/api/apartments/{ids["apt"]["A-101"]}', headers=auth["admin"]
        ).status_code
        == 409
    )
    assert client.delete(f"/api/purchases/1", headers=auth["admin"]).status_code == 405
    assert_ok(
        client.get(f'/api/apartments/{ids["apt"]["A-101"]}', headers=auth["admin"])
    )


def test_auth_rate_limit_and_generic_reset_response(client):
    for _ in range(10):
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "unknown@example.com", "password": "incorrect"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "unknown@example.com", "password": "incorrect"},
        ).status_code
        == 429
    )
    known = client.post(
        "/api/auth/reset-request", json={"email": "yasmine@residia.demo"}
    )
    unknown = client.post(
        "/api/auth/reset-request", json={"email": "unknown@example.com"}
    )
    assert known.json() == unknown.json()


def test_development_links_are_absent_in_production(client, auth, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "environment", "production")
    assert (
        client.get("/api/auth/development-links", headers=auth["admin"]).status_code
        == 404
    )


def test_ticket_resolved_only_after_all_associated_interventions_closed(
    client, auth, ids
):
    extra = assert_ok(
        client.post(
            "/api/interventions",
            headers=auth["admin"],
            json={
                "title": "Deuxième visite de contrôle",
                "building_id": ids["building"],
                "apartment_id": ids["apt"]["A-101"],
                "ticket_id": ids["ticket"],
                "technician_id": ids["user"]["amine"],
                "description": "Vérifier la seconde zone concernée.",
                "scheduled_date": str(date.today()),
                "priority": "medium",
            },
        ),
        201,
    )
    first = ids["intervention"]["INT-2026-0002"]
    for iid in (first, extra["id"]):
        assert_ok(
            client.post(
                f"/api/interventions/{iid}/progress",
                headers=auth["tech"],
                json={"status": "in_progress"},
            )
        )
        assert_ok(
            client.post(
                f"/api/interventions/{iid}/progress",
                headers=auth["tech"],
                json={
                    "status": "completed",
                    "completion_report": "Travaux réalisés et vérifiés sur site.",
                },
            )
        )
        assert_ok(
            client.post(
                f"/api/interventions/{iid}/progress",
                headers=auth["admin"],
                json={"status": "closed"},
            )
        )
        status = assert_ok(
            client.get(f'/api/tickets/{ids["ticket"]}', headers=auth["client"])
        )["status"]
        assert status == "in_progress"


def test_password_spaces_preserved(client, auth):
    user = assert_ok(
        client.post(
            "/api/users",
            headers=auth["admin"],
            json={
                "name": "Client Espaces",
                "email": "espaces@example.com",
                "role": "client",
            },
        ),
        201,
    )
    token = parse_qs(urlparse(user["activation_link"]).query)["token"][0]
    password = "  SecretPersonnel2026!  "
    assert_ok(
        client.post("/api/auth/activate", json={"token": token, "password": password})
    )
    assert_ok(
        client.post(
            "/api/auth/login",
            json={"email": "espaces@example.com", "password": password},
        )
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "espaces@example.com", "password": password.strip()},
        ).status_code
        == 401
    )


def test_openapi_schema_is_not_published_in_production(monkeypatch):
    import importlib
    from app import config, main
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("SMTP_HOST", "smtp.invalid")
    monkeypatch.setenv("FRONTEND_URL", "https://residia.invalid")
    monkeypatch.setenv("DEMO_SEED", "false")
    try:
        importlib.reload(config); importlib.reload(main)
        assert main.app.openapi_url is None and main.app.docs_url is None and main.app.redoc_url is None
    finally:
        monkeypatch.undo(); importlib.reload(config); importlib.reload(main)
    assert main.app.openapi_url == "/api/openapi.json"
