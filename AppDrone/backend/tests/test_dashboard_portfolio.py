"""Dashboard overview counts follow each role's permissions."""


def _total(client, headers, kind):
    body = client.get(f"/api/{kind}?page_size=1", headers=headers).json()
    return body["total"] if isinstance(body, dict) and "total" in body else len(body.get("items", body))


def test_portfolio_counts_match_what_each_role_can_list(client, auth):
    for role in ("admin", "client", "other", "tech"):
        data = client.get("/api/dashboard", headers=auth[role]).json()
        portfolio = data["portfolio"]
        for kind in ("residences", "buildings", "apartments"):
            assert portfolio[kind] == _total(client, auth[role], kind), (role, kind)
        assert ("missions_active" in portfolio) is (role == "admin")


def test_activity_feed_hides_logins(client, auth):
    activity = client.get("/api/dashboard", headers=auth["admin"]).json()["activity"]
    assert all(item.get("action") not in {"Connexion", "Run Saada importé"} for item in activity)
