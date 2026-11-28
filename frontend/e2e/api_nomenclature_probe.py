"""Direct API probe (isolated stack only) for the short building/apartment codes.

Usage: python3 api_nomenclature_probe.py [base=http://localhost:8001]
Writes only to the isolated database: never point it at the live stack.
"""
import json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001").rstrip("/")
assert ":8001" in BASE, "isolated stack only"
PASSWORD = os.environ["DEMO_PASSWORD"]


def call(method, path, token=None, body=None):
    req = urllib.request.Request(BASE + "/api" + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def login(email):
    status, body = call("POST", "/auth/login", body={"email": email, "password": PASSWORD})
    assert status == 200, (email, status, body)
    return body["access_token"]


results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("OK   " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))


admin, client = login("admin@residia.demo"), login("yasmine@residia.demo")
stamp = str(int(time.time()))
status, residence = call("POST", "/residences", admin, {"name": f"Résidence sonde {stamp}", "address": "1 rue Sonde", "city": "Casablanca", "description": ""})
check("création résidence", status == 201, status)
rid = residence["id"]
s1, b1 = call("POST", "/buildings", admin, {"residence_id": rid, "name": "Bloc nord", "description": ""})
s2, b2 = call("POST", "/buildings", admin, {"residence_id": rid, "name": "Bâtiment C · Palmier", "description": ""})
check("1er bâtiment → code A", s1 == 201 and b1.get("code") == "A", (s1, b1.get("code")))
check("nom « Bâtiment C » garde la lettre C", s2 == 201 and b2.get("code") == "C", (s2, b2.get("code")))
s, body = call("POST", "/buildings", admin, {"residence_id": rid, "name": "Bloc nord", "description": ""})
check("doublon de nom refusé (409)", s == 409, s)
s, body = call("POST", "/buildings", client, {"residence_id": rid, "name": "Intrus", "description": ""})
check("client ne peut pas créer de bâtiment", s in (401, 403), s)
s, body = call("POST", "/apartments", admin, {"building_id": 999999, "reference": f"P-{stamp}-X", "floor": 0, "surface": 50, "rooms": 2})
check("bâtiment inexistant refusé", 400 <= s < 500 and s != 500, s)
s, body = call("POST", "/apartments", admin, {"building_id": b1["id"], "reference": f"P-{stamp}-0", "floor": 0, "surface": -3, "rooms": 2})
check("surface négative refusée (422)", s == 422, s)
s, body = call("POST", "/apartments", admin, {"building_id": b1["id"], "reference": "", "floor": 0, "surface": 50, "rooms": 2})
check("référence vide refusée (422)", s == 422, s)
s, body = call("POST", "/apartments", admin, {"building_id": b1["id"], "reference": f"P-{stamp}-1", "floor": 0, "surface": 50, "rooms": 2, "code": "ZZ9"})
check("code imposé par le client HTTP refusé (422)", s == 422, s)
s, first = call("POST", "/apartments", admin, {"building_id": b1["id"], "reference": f"P-{stamp}-1", "floor": 0, "surface": 50, "rooms": 2})
check("1er appartement → A1", s == 201 and first.get("code") == "A1", (s, first.get("code")))
s, body = call("POST", "/apartments", admin, {"building_id": b1["id"], "reference": f"P-{stamp}-1", "floor": 0, "surface": 50, "rooms": 2})
check("référence d’appartement en double refusée (409)", s == 409, s)


def create(i):
    return call("POST", "/apartments", admin, {"building_id": b1["id"], "reference": f"P-{stamp}-C{i}", "floor": 1, "surface": 40 + i, "rooms": 2})

with ThreadPoolExecutor(max_workers=8) as pool:
    concurrent = list(pool.map(create, range(8)))
codes = [b.get("code") for s, b in concurrent if s == 201]
statuses = [s for s, _ in concurrent]
check("8 créations simultanées : toutes acceptées", statuses.count(201) == 8, statuses)
check("8 créations simultanées : codes uniques", len(codes) == len(set(codes)), sorted(codes))
s, listing = call("GET", f"/apartments?page_size=100&q=P-{stamp}", admin)
check("liste triée A1, A2…", [a["code"] for a in listing["items"]] == sorted([a["code"] for a in listing["items"]], key=lambda c: int(c[1:])),
      [a["code"] for a in listing["items"]])
s, body = call("GET", "/buildings?page_size=100", client)
s2, dash = call("GET", "/dashboard", client)
check("client : tableau de bord = bâtiments visibles", dash["portfolio"]["buildings"] == body["total"], (dash["portfolio"]["buildings"], body["total"]))
check("client : pas de données de missions drone", "missions_active" not in dash["portfolio"])
s, body = call("GET", "/saada/missions", client)
check("client : missions drone refusées (403)", s == 403, s)
print(json.dumps({"passed": sum(r[1] for r in results), "total": len(results)}))
