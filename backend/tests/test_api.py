def test_health_reports_loaded_index(client):
    assert client.get("/api/health").json() == {"status": "ok", "index_loaded": True, "detail": None}


def test_missing_index_gives_clear_503(empty_client):
    assert empty_client.get("/api/health").json()["index_loaded"] is False
    r = empty_client.get("/api/search", params={"q": "dishwasher"})
    assert r.status_code == 503
    assert "No search index" in r.json()["detail"]


def test_stats(client):
    s = client.get("/api/stats").json()
    assert s["products"] == 12
    assert {c["id"] for c in s["categories"]} == {"All_Beauty", "Appliances", "Video_Games"}
    assert s["models_available"] == ["w2v", "bm25"]


def test_w2v_search_returns_k_sorted_results(client):
    r = client.get("/api/search", params={"q": "quiet dishwasher for a small apartment", "k": 5}).json()
    assert r["model"] == "w2v"
    assert len(r["results"]) == 5
    scores = [x["score"] for x in r["results"]]
    assert scores == sorted(scores, reverse=True)
    assert all(-1.0001 <= s <= 1.0001 for s in scores)
    assert [x["rank"] for x in r["results"]] == [1, 2, 3, 4, 5]
    assert r["results"][0]["snippet"]


def test_bm25_finds_exact_keyword(client):
    r = client.get("/api/search", params={"q": "dishwasher", "model": "bm25"}).json()
    assert r["results"][0]["asin"] == "A1"


def test_category_filter(client):
    r = client.get("/api/search", params={"q": "relaxing game", "category": "Video_Games"}).json()
    assert r["results"] and all(x["category"] == "Video_Games" for x in r["results"])
    assert r["candidates"] == 4


def test_price_filter_excludes_expensive_items(client):
    r = client.get("/api/search", params={"q": "washer", "max_price": 100}).json()
    assert all(x["price"] <= 100 for x in r["results"])


def test_unknown_words_are_reported(client):
    r = client.get("/api/search", params={"q": "zzzqqq xxyyzz"}).json()
    assert r["results"] == []
    assert r["unknown_words"] == ["zzzqqq", "xxyyzz"]
    assert r["message"] or r["fallback"]


def test_validation_errors(client):
    assert client.get("/api/search", params={"q": ""}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "k": 0}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "category": "Books"}).status_code == 422


def test_product_detail_and_404(client):
    p = client.get("/api/products/G2", params={"q": "stick drift"}).json()
    assert p["title"] == "Pro Wireless Controller"
    assert p["reviews"] and "similarity" in p["reviews"][0]
    assert client.get("/api/products/NOPE").status_code == 404


def test_similar_products_exclude_itself(client):
    items = client.get("/api/products/B1/similar", params={"k": 3}).json()
    assert len(items) == 3 and all(i["asin"] != "B1" for i in items)


def test_suggest(client):
    assert "dishwasher" in client.get("/api/suggest", params={"prefix": "dish"}).json()


def test_stats_reports_whether_the_index_is_lite(client):
    assert client.get("/api/stats").json()["lite"] is False
    svc = client.app.state.search
    svc.meta["lite"] = True
    try:
        assert client.get("/api/stats").json()["lite"] is True
    finally:
        svc.meta.pop("lite")
