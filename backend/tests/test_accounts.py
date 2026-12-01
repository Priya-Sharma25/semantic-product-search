"""Accounts, search history and saved products."""
import itertools

_n = itertools.count()


def _register(client, password="correct-horse-battery"):
    email = f"user{next(_n)}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": password, "name": "Test User"})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_register_login_and_me(client):
    email, auth = _register(client)
    assert client.get("/api/auth/me", headers=auth).json()["email"] == email
    login = client.post("/api/auth/login", json={"email": email.upper(), "password": "correct-horse-battery"})
    assert login.status_code == 200 and login.json()["user"]["role"] == "shopper"


def test_register_validation_and_duplicates(client):
    email, _ = _register(client)
    dup = client.post("/api/auth/register", json={"email": email, "password": "another-password"})
    assert dup.status_code == 409 and "already has an account" in dup.json()["detail"]
    assert client.post("/api/auth/register", json={"email": "not-an-email", "password": "long-enough-1"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "a@b.co", "password": "short"}).status_code == 422


def test_wrong_password_and_bad_tokens(client):
    email, _ = _register(client)
    assert client.post("/api/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_password_is_hashed(client):
    email, _ = _register(client, password="plain-text-never-stored")
    from sqlalchemy import select
    from app.db import User
    with client.app.state.sessionmaker() as db:
        user = db.scalar(select(User).where(User.email == email))
    assert user.password_hash.startswith("$2") and "plain-text" not in user.password_hash


def test_history_records_signed_in_searches_only(client):
    _, auth = _register(client)
    client.get("/api/search", params={"q": "quiet dishwasher"}, headers=auth)
    client.get("/api/search", params={"q": "relaxing game", "model": "bm25"}, headers=auth)
    client.get("/api/search", params={"q": "guest search"})                  # guest: not recorded
    hist = client.get("/api/me/history", headers=auth).json()
    assert [h["query"] for h in hist] == ["relaxing game", "quiet dishwasher"]
    assert hist[0]["model"] == "bm25"
    assert client.get("/api/me/history").status_code == 401


def test_history_delete_and_clear_are_private(client):
    _, alice = _register(client)
    _, bob = _register(client)
    client.get("/api/search", params={"q": "kettle"}, headers=alice)
    client.get("/api/search", params={"q": "frizz"}, headers=alice)
    item = client.get("/api/me/history", headers=alice).json()[0]
    assert client.delete(f"/api/me/history/{item['id']}", headers=bob).status_code == 404   # not Bob's
    assert client.delete(f"/api/me/history/{item['id']}", headers=alice).status_code == 204
    assert len(client.get("/api/me/history", headers=alice).json()) == 1
    assert client.delete("/api/me/history", headers=alice).status_code == 204
    assert client.get("/api/me/history", headers=alice).json() == []


def test_saved_products(client):
    _, auth = _register(client)
    assert client.post("/api/me/saved/A1", headers=auth).status_code == 204
    assert client.post("/api/me/saved/A1", headers=auth).status_code == 204          # saving twice is harmless
    assert client.post("/api/me/saved/G2", headers=auth).status_code == 204
    assert client.post("/api/me/saved/NOPE", headers=auth).status_code == 404
    saved = client.get("/api/me/saved", headers=auth).json()
    assert {s["asin"] for s in saved} == {"A1", "G2"} and all("saved_at" in s for s in saved)
    assert set(client.get("/api/me/saved/ids", headers=auth).json()) == {"A1", "G2"}
    assert client.delete("/api/me/saved/A1", headers=auth).status_code == 204
    assert client.get("/api/me/saved/ids", headers=auth).json() == ["G2"]
    assert client.post("/api/me/saved/A1").status_code == 401


def test_timestamps_are_sent_as_utc(client):
    _, auth = _register(client)
    client.get("/api/search", params={"q": "kettle"}, headers=auth)
    created = client.get("/api/me/history", headers=auth).json()[0]["created_at"]
    assert created.endswith("Z") or created.endswith("+00:00")


def _fresh_app(settings, data_dir):
    from fastapi.testclient import TestClient
    from app.main import create_app
    return TestClient(create_app(settings.model_copy(update={"data_dir": data_dir})))


def test_token_from_an_earlier_database_is_rejected(settings, tmp_path):
    """Render's free disk is wiped on restart. A token issued before that must not match the new user
    who happens to receive the same id."""
    with _fresh_app(settings, tmp_path / "before") as c:
        r = c.post("/api/auth/register", json={"email": "first@example.com", "password": "first-password"})
        old = {"Authorization": f"Bearer {r.json()['access_token']}"}
        first_id = r.json()["user"]["id"]
    with _fresh_app(settings, tmp_path / "after") as c:           # same secret, brand-new database
        r = c.post("/api/auth/register", json={"email": "second@example.com", "password": "second-password"})
        assert r.json()["user"]["id"] == first_id                  # the id really is reused
        assert c.get("/api/auth/me", headers=old).status_code == 401
        assert c.get("/api/me/history", headers=old).status_code == 401
        assert c.get("/api/search", params={"q": "kettle"}, headers=old).status_code == 200   # still works as a guest


def test_token_survives_a_restart_with_the_same_database(settings, tmp_path):
    with _fresh_app(settings, tmp_path / "db") as c:
        r = c.post("/api/auth/register", json={"email": "keep@example.com", "password": "keep-password"})
        auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    with _fresh_app(settings, tmp_path / "db") as c:
        assert c.get("/api/auth/me", headers=auth).json()["email"] == "keep@example.com"


def test_a_repeated_search_is_recorded_once(client):
    """React runs effects twice in development, and refreshes repeat requests: one search, one history row."""
    _, auth = _register(client)
    for _ in range(2):
        client.get("/api/search", params={"q": "kettle"}, headers=auth)
    client.get("/api/search", params={"q": "kettle", "model": "bm25"}, headers=auth)     # another model is a new search
    client.get("/api/search", params={"q": "kettle descaler"}, headers=auth)             # so is another query
    hist = client.get("/api/me/history", headers=auth).json()
    assert [h["query"] for h in hist] == ["kettle descaler", "kettle", "kettle"]
    assert [h["model"] for h in hist[1:]] == ["bm25", "w2v"]


def test_the_same_search_later_is_recorded_again(client, monkeypatch):
    from datetime import timedelta
    from app.routers import search as search_router
    _, auth = _register(client)
    monkeypatch.setattr(search_router, "DUPLICATE_WINDOW", timedelta(0))
    for _ in range(2):
        client.get("/api/search", params={"q": "kettle"}, headers=auth)
    assert len(client.get("/api/me/history", headers=auth).json()) == 2
