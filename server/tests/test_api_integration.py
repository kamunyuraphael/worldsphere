"""API integration tests against a real PostgreSQL database (Objectives I and the Communities add-on).

They are skipped unless DATABASE_URL points at a disposable database, because they create real rows:

    DATABASE_URL=postgresql://user@localhost:5432/wstest AUTH_SECRET=<40+ characters> pytest

The migrations run when the application starts, so constraints, cascades and unique indexes are the real ones.
"""
import base64
import json
import os
import time
import uuid

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")

os.environ.setdefault("AUTH_SECRET", "test-secret-" + "x" * 40)
os.environ.setdefault("AUTH_RATE_LIMIT_PER_MINUTE", "1000")

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, db, login_rate_limit  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "Str0ng!Passw0rd-for-tests"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def new_user(client, name="Test User"):
    email = f"{uuid.uuid4().hex[:12]}@example.com"
    r = client.post("/auth/signup", json={"name": name, "email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    body = r.json()
    return {"id": body["user"]["id"], "email": email, "headers": {"Authorization": f"Bearer {body['token']}"}}


# ------------------------------------------------------------------ health and authentication (FR-01, FR-02)

def test_health_reports_database_ready(client):
    body = client.get("/health").json()
    assert body["database_ready"] is True and body["status"] == "ok"


def test_signup_rejects_weak_input_and_duplicate_emails(client):
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    assert client.post("/auth/signup", json={"name": "A", "email": email, "password": "short"}).status_code in (400, 422)
    assert client.post("/auth/signup", json={"name": "A", "email": email, "password": "password123"}).status_code == 400
    assert client.post("/auth/signup", json={"name": "A", "email": email, "password": email}).status_code == 400
    assert client.post("/auth/signup", json={"name": "A", "email": "not-an-email", "password": PASSWORD}).status_code == 400
    assert client.post("/auth/signup", json={"name": "A", "email": email, "password": PASSWORD}).status_code == 200
    assert client.post("/auth/signup", json={"name": "B", "email": email.upper(), "password": PASSWORD}).status_code == 409


def test_login_uses_the_same_message_for_unknown_email_and_wrong_password(client):
    user = new_user(client)
    assert client.post("/auth/login", json={"email": user["email"], "password": PASSWORD}).status_code == 200
    wrong = client.post("/auth/login", json={"email": user["email"], "password": "nope-nope-nope"})
    unknown = client.post("/auth/login", json={"email": "ghost@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]


def test_me_requires_a_valid_unexpired_token(client):
    user = new_user(client)
    assert client.get("/auth/me", headers=user["headers"]).json()["email"] == user["email"]
    assert client.get("/auth/me").status_code == 401
    token = user["headers"]["Authorization"].split()[1]
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token[:-3]}abc"}).status_code == 401
    body, _, sig = token.partition(".")
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    payload["exp"] = int(time.time()) - 10
    expired_body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).rstrip(b"=").decode()
    forged = f"{expired_body}.{sig}"  # old signature, so it is rejected even before the expiry check
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    assert auth.verify_token(auth.create_token(user["id"], user["email"])) is not None


def test_repeated_login_attempts_are_limited(client, monkeypatch):
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "3")
    login_rate_limit._EVENTS.clear()
    codes = [client.post("/auth/login", json={"email": "x@example.com", "password": "whatever1"}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]
    login_rate_limit._EVENTS.clear()


# ------------------------------------------------------------------ favourites (FR-03)

def test_favourites_add_list_remove_and_never_duplicate(client):
    a, b = new_user(client), new_user(client)
    fav = {"key": "5219404", "source": "gbif", "name": "African Elephant", "scientificName": "Loxodonta africana"}
    assert client.post("/favorites", json=fav, headers=a["headers"]).status_code == 200
    assert client.post("/favorites", json=fav, headers=a["headers"]).status_code == 200
    assert len(client.get("/favorites", headers=a["headers"]).json()) == 1
    assert client.get("/favorites", headers=b["headers"]).json() == []
    assert client.post("/favorites", json={**fav, "source": "bogus"}, headers=a["headers"]).status_code == 422
    assert client.delete("/favorites/gbif/5219404", headers=a["headers"]).status_code in (200, 204)
    assert client.get("/favorites", headers=a["headers"]).json() == []
    assert client.get("/favorites").status_code == 401


# ------------------------------------------------------------------ trips and budgets (FR-04 to FR-07)

def test_trip_validation_duplicate_and_delete(client):
    a = new_user(client)
    bad_dates = {"title": "T", "startDate": "2026-08-10", "endDate": "2026-08-01"}
    assert client.post("/account/trips", json=bad_dates, headers=a["headers"]).status_code == 422
    assert client.post("/account/trips", json={"title": "T", "travelers": 101}, headers=a["headers"]).status_code == 422
    trip = client.post("/account/trips", json={"title": "Mara", "destination": "Maasai Mara", "travelers": 2}, headers=a["headers"])
    assert trip.status_code == 201
    tid = trip.json()["id"]
    assert client.patch(f"/account/trips/{tid}", json={"notes": "Go in July"}, headers=a["headers"]).json()["notes"] == "Go in July"
    assert client.post(f"/account/trips/{tid}/duplicate", headers=a["headers"]).status_code == 201
    assert client.delete(f"/account/trips/{tid}", headers=a["headers"]).status_code == 204
    assert client.get(f"/account/trips/{tid}", headers=a["headers"]).status_code == 404


def test_budget_totals_replace_duplicate_and_cascade(client):
    a = new_user(client)
    budget = {"title": "Diani", "currency": "KES", "targetMinor": 5_000_000, "travelers": 2, "durationDays": 5,
              "expenses": [{"category": "Accommodation", "label": "Hotel", "amountMinor": 3_000_000},
                           {"category": "Food", "label": "Meals", "amountMinor": 1_000_000}]}
    r = client.post("/account/budgets", json=budget, headers=a["headers"])
    assert r.status_code == 201
    b = r.json()
    assert (b["totalMinor"], b["remainingMinor"], b["perTravelerMinor"], b["perDayMinor"]) == (4_000_000, 1_000_000, 2_000_000, 800_000)
    bid = b["id"]
    replaced = client.put(f"/account/budgets/{bid}", json={**budget, "expenses": budget["expenses"][:1]}, headers=a["headers"]).json()
    assert replaced["totalMinor"] == 3_000_000 and len(replaced["expenses"]) == 1
    copy = client.post(f"/account/budgets/{bid}/duplicate", headers=a["headers"]).json()
    assert copy["id"] != bid and copy["totalMinor"] == 3_000_000
    for bad in ({"currency": "kes"}, {"targetMinor": -1}, {"durationDays": 0}, {"expenses": [{"category": "x", "label": "y", "amountMinor": -5}]}):
        assert client.post("/account/budgets", json={**budget, **bad}, headers=a["headers"]).status_code == 422
    assert client.delete(f"/account/budgets/{bid}", headers=a["headers"]).status_code == 204
    with db.connect() as conn:
        left = conn.execute("SELECT COUNT(*) AS n FROM budget_expenses WHERE budget_plan_id = %s", (bid,)).fetchone()["n"]
    assert left == 0, "expense lines must be removed with their budget"


def test_a_user_can_only_reach_their_own_data(client):
    a, b = new_user(client), new_user(client)
    trip = client.post("/account/trips", json={"title": "Private"}, headers=a["headers"]).json()
    budget = client.post("/account/budgets", json={"title": "Private", "currency": "USD"}, headers=a["headers"]).json()
    plan = client.post("/account/plans", json={"title": "P", "destination": "Nairobi", "planText": "Day 1"}, headers=a["headers"]).json()
    for method, path, body in (
        ("get", f"/account/trips/{trip['id']}", None), ("patch", f"/account/trips/{trip['id']}", {"title": "hacked"}),
        ("delete", f"/account/trips/{trip['id']}", None), ("post", f"/account/trips/{trip['id']}/duplicate", None),
        ("get", f"/account/budgets/{budget['id']}", None), ("put", f"/account/budgets/{budget['id']}", {"title": "h", "currency": "USD"}),
        ("delete", f"/account/budgets/{budget['id']}", None), ("get", f"/account/plans/{plan['id']}", None),
        ("delete", f"/account/plans/{plan['id']}", None),
    ):
        r = getattr(client, method)(path, headers=b["headers"], **({"json": body} if body is not None else {}))
        assert r.status_code == 404, f"{method.upper()} {path} -> {r.status_code}"
    # B cannot attach their own budget or plan to A's trip either.
    attach = client.post("/account/budgets", json={"title": "x", "currency": "USD", "savedTripId": trip["id"]}, headers=b["headers"])
    assert attach.status_code == 404
    # A's data is untouched and B's dashboard is empty.
    assert client.get(f"/account/trips/{trip['id']}", headers=a["headers"]).json()["title"] == "Private"
    dash = client.get("/account/dashboard", headers=b["headers"]).json()
    assert dash["trips"] == [] and dash["budgets"] == [] and dash["plans"] == []
    assert client.get("/account/dashboard").status_code == 401


# ------------------------------------------------------------------ Communities add-on

def test_circles_join_leave_roster_and_discussion_flow(client):
    a, b, c = new_user(client, "Ann"), new_user(client, "Ben"), new_user(client, "Cy")
    slug = "wildlife-guild"
    assert any(x["slug"] == slug for x in client.get("/communities/circles").json()["circles"])
    assert client.post(f"/communities/circles/{slug}/join", headers=a["headers"]).json()["joined"] is True
    count = client.post(f"/communities/circles/{slug}/join", headers=a["headers"]).json()["memberCount"]  # repeat join is harmless
    assert client.post(f"/communities/circles/{slug}/join", headers=a["headers"]).json()["memberCount"] == count
    assert "members" not in client.get(f"/communities/circles/{slug}", headers=b["headers"]).json() or \
        not client.get(f"/communities/circles/{slug}", headers=b["headers"]).json().get("members")
    base = f"/communities/circles/{slug}/threads"
    assert client.get(base, headers=b["headers"]).status_code == 403          # not a member
    assert client.post(base, json={"title": "Hello", "body": "x"}, headers=b["headers"]).status_code == 403
    t = client.post(base, json={"title": "Acacia guide?", "body": "Looking for one"}, headers=a["headers"])
    assert t.status_code == 201
    tid = t.json()["id"]
    client.post(f"/communities/circles/{slug}/join", headers=b["headers"])
    assert client.post(f"{base}/{tid}/replies", json={"body": "Try the Kenya trees book"}, headers=b["headers"]).status_code == 201
    detail = client.get(f"{base}/{tid}", headers=a["headers"]).json()
    assert len(detail["replies"]) == 1 and detail["replies"][0]["mine"] is False
    assert client.delete(f"{base}/{tid}", headers=b["headers"]).status_code == 403    # only the author deletes
    assert client.delete(f"{base}/{tid}", headers=a["headers"]).status_code == 204
    assert client.get(f"{base}/{tid}", headers=a["headers"]).status_code == 404
    assert client.delete(f"/communities/circles/{slug}/join", headers=c["headers"]).status_code == 200


def test_reports_hide_a_post_after_three_members_and_posting_is_rate_limited(client):
    users = [new_user(client, f"M{i}") for i in range(5)]
    slug = "flora-circle"
    for u in users:
        assert client.post(f"/communities/circles/{slug}/join", headers=u["headers"]).status_code == 200
    base = f"/communities/circles/{slug}/threads"
    tid = client.post(base, json={"title": "Spam spam", "body": "buy now"}, headers=users[0]["headers"]).json()["id"]
    assert client.post(f"{base}/{tid}/report", json={}, headers=users[0]["headers"]).status_code == 400
    for u in users[1:3]:
        assert client.post(f"{base}/{tid}/report", json={"reason": "spam"}, headers=u["headers"]).status_code == 204
    assert client.post(f"{base}/{tid}/report", json={}, headers=users[2]["headers"]).status_code == 204  # same member twice counts once
    visible = lambda u: [x["id"] for x in client.get(base, headers=u["headers"]).json()["threads"]]
    assert tid in visible(users[3])
    assert client.post(f"{base}/{tid}/report", json={}, headers=users[3]["headers"]).status_code == 204
    assert tid not in visible(users[4]) and client.get(f"{base}/{tid}", headers=users[4]["headers"]).status_code == 404
    own = [x for x in client.get(base, headers=users[0]["headers"]).json()["threads"] if x["id"] == tid][0]
    assert own["hidden"] is True
    # Rate limit: the author has made one post so far, so the sixth post inside a minute is refused.
    codes = [client.post(f"{base}/{tid}/replies", json={"body": f"r{i}"}, headers=users[0]["headers"]).status_code for i in range(6)]
    assert codes[:4] == [201] * 4 and codes[-1] == 429
