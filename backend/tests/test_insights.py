"""Compare, evaluation dashboard API and embedding explorer."""
from sqlalchemy import select

from app.core.security import hash_password
from app.db import User


def _login_as(client, role):
    email = f"{role}-insights@example.com"
    with client.app.state.sessionmaker() as db:
        if db.scalar(select(User).where(User.email == email)) is None:
            db.add(User(email=email, name=role, role=role, password_hash=hash_password("insights-password")))
            db.commit()
    token = client.post("/api/auth/login", json={"email": email, "password": "insights-password"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_compare_returns_both_models(client):
    r = client.get("/api/compare", params={"q": "dishwasher", "k": 5}).json()
    assert [c["model"] for c in r["columns"]] == ["w2v", "bm25"]
    assert all(len(c["results"]) <= 5 for c in r["columns"])
    assert r["labeled_query"] is None and r["columns"][0]["recall_at_10"] is None
    assert 0 <= r["overlap"] <= 5


def test_compare_marks_labels_for_a_labeled_query(client):
    r = client.get("/api/compare", params={"q": "Quiet  dishwasher for a small apartment"}).json()
    assert r["labeled_query"] == "a18" and r["relevant_total"] > 0
    col = r["columns"][0]
    assert col["recall_at_10"] is not None and all(x["relevant"] is not None for x in col["results"])


def test_eval_endpoints_need_results_then_analyst_can_run(client):
    shopper, analyst = _login_as(client, "shopper"), _login_as(client, "analyst")
    assert client.post("/api/eval/run", headers=shopper).status_code == 403
    assert client.post("/api/eval/run").status_code == 401
    run = client.post("/api/eval/run", headers=analyst)
    assert run.status_code == 200, run.text
    summary = client.get("/api/eval/summary").json()
    assert summary["split"] == "dev" and {m["model"] for m in summary["models"]} == {"bm25", "w2v"}
    assert len(summary["recall_curve"]["w2v"]) == 20
    assert set(summary["by_style"]["w2v"]) == {"keyword", "descriptive", "problem"}
    rows = client.get("/api/eval/queries").json()
    assert len(rows) == 2 * 78                                   # dev queries only, both models
    assert rows == sorted(rows, key=lambda r: (r["reciprocal_rank"], r["recall_at_10"]))


def test_embedding_explorer(client):
    n = client.get("/api/embeddings/neighbors", params={"word": "dishwasher", "k": 3}).json()
    assert len(n["neighbours"]) == 3 and all(-1 <= x["score"] <= 1 for x in n["neighbours"])
    assert client.get("/api/embeddings/neighbors", params={"word": "zzzqqq"}).status_code == 404
    a = client.get("/api/embeddings/analogy", params={"positive": ["dishwasher", "clothes"], "negative": ["dishes"]})
    assert a.status_code == 200 and len(a.json()["results"]) == 5
    assert client.get("/api/embeddings/analogy", params={"positive": ["zzzqqq"]}).status_code == 404
    pts = client.get("/api/embeddings/projection").json()
    assert all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in pts)
    info = client.get("/api/embeddings/info").json()
    assert info["vector_size"] == 24 and info["vocabulary"] > 0


def test_eval_run_can_be_disabled_for_deployments(settings):
    from fastapi.testclient import TestClient
    from app.main import create_app
    s = settings.model_copy(update={"allow_eval_run": False, "database_path": settings.data_dir / "deploy.sqlite"})
    with TestClient(create_app(s)) as c:
        assert c.post("/api/eval/run", headers=_login_as(c, "analyst")).status_code == 403


def test_demo_users_are_created_at_startup(settings):
    from fastapi.testclient import TestClient
    from app.main import create_app
    s = settings.model_copy(update={"demo_password": "demo-test-password", "database_path": settings.data_dir / "demo.sqlite"})
    with TestClient(create_app(s)) as c:
        r = c.post("/api/auth/login", json={"email": "analyst@reviewlens.demo", "password": "demo-test-password"})
        assert r.status_code == 200 and r.json()["user"]["role"] == "analyst"


def test_archive_extraction_refuses_path_traversal(tmp_path):
    import io
    import tarfile
    import pytest
    from pipeline.fetch_artifacts import safe_extract
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = b"x"
        info = tarfile.TarInfo("../escape.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    buf.seek(0)
    with tarfile.open(fileobj=buf, mode="r:gz") as tar, pytest.raises(SystemExit):
        safe_extract(tar, tmp_path / "dest")
    assert not (tmp_path / "escape.txt").exists()


def test_precomputed_projection_is_used(client):
    import json
    svc = client.app.state.search
    path = svc.index_dir / "projection.json"
    saved = [{"word": "stored", "x": 0.5, "y": 0.5, "group": "Appliances"}]
    old = getattr(svc, "_projection", None)
    try:
        svc._projection = None
        path.write_text(json.dumps(saved))
        assert client.get("/api/embeddings/projection").json() == saved
    finally:
        path.unlink()
        svc._projection = old
