"""Builds a tiny end-to-end index (fake products, real pipeline code) once per test session."""
import random

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from pipeline.build_corpus import build_corpus
from pipeline.build_index import build_index
from pipeline.train_w2v import train

PRODUCTS = {
    "All_Beauty": [
        ("B1", "Gentle Hydrating Face Cleanser", 12.0, ["gentle cleanser for sensitive skin", "my skin is soft and calm", "mild face wash no irritation"]),
        ("B2", "Mineral Sunscreen SPF 50", 15.0, ["sunscreen without white cast", "no white cast on dark skin", "light sunscreen for daily use"]),
        ("B3", "Argan Hair Oil for Frizz", 18.0, ["hair oil stops frizz", "smooth hair in humidity", "frizz free shiny hair"]),
        ("B4", "Matte Liquid Lipstick", 9.0, ["lipstick lasts all day", "long lasting lip color", "matte lipstick does not dry lips"]),
    ],
    "Appliances": [
        ("A1", "Compact Countertop Dishwasher", 289.0, ["quiet dishwasher for small apartment", "silent dishwasher in my studio", "compact dishwasher cleans dishes"]),
        ("A2", "Refrigerator Water Filter", 25.0, ["water filter removes bad taste", "fresh water from the fridge filter", "filter fits my refrigerator"]),
        ("A3", "Portable Washing Machine", 199.0, ["small washer for apartment", "compact washing machine for clothes", "quiet washer spins well"]),
        ("A4", "Stainless Steel Electric Kettle", 35.0, ["kettle boils water fast", "electric kettle for tea", "steel kettle stays hot"]),
    ],
    "Video_Games": [
        ("G1", "Cozy Island Builder", 49.0, ["relaxing game for kids", "calm cozy game to play with family", "children love this relaxing game"]),
        ("G2", "Pro Wireless Controller", 59.0, ["controller without stick drift", "wireless controller no drift", "controller battery lasts long"]),
        ("G3", "Racing Wheel and Pedals", 199.0, ["racing wheel feels real", "wheel and pedals for racing games", "racing game wheel"]),
        ("G4", "Space Shooter Deluxe", 29.0, ["fast shooter game with lag", "shooter game is hard", "space shooter game fun"]),
    ],
}


def _write_interim(interim_dir):
    rng = random.Random(0)
    interim_dir.mkdir(parents=True, exist_ok=True)
    for cat, items in PRODUCTS.items():
        prods, revs, train_texts = [], [], []
        for asin, title, price, sentences in items:
            prods.append({"parent_asin": asin, "category": cat, "title": title, "store": "Test Store",
                          "price": price, "average_rating": 4.0 + rng.random(), "rating_number": 50 + rng.randint(0, 500),
                          "features": "", "description": "", "categories": cat, "image_url": None, "n_reviews": 6})
            for j in range(6):
                s = sentences[j % len(sentences)]
                text = f"{s}. I recommend it. {sentences[(j + 1) % len(sentences)]}."
                revs.append({"parent_asin": asin, "rating": 5.0, "title": "Great", "text": text,
                             "helpful_vote": 6 - j, "verified_purchase": True})
        for _ in range(40):  # repeated sentences give Word2Vec enough co-occurrence to learn from
            for _, _, _, sentences in items:
                train_texts.append(" ".join(rng.sample(sentences, len(sentences))))
        pd.DataFrame(prods).to_parquet(interim_dir / f"{cat}_products.parquet", index=False)
        pd.DataFrame(revs).to_parquet(interim_dir / f"{cat}_reviews.parquet", index=False)
        pd.DataFrame({"text": train_texts}).to_parquet(interim_dir / f"{cat}_train.parquet", index=False)


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    root = tmp_path_factory.mktemp("reviewlens")
    s = Settings(data_dir=root / "data", artifacts_dir=root / "artifacts", index_name="test")
    cats = list(PRODUCTS)
    _write_interim(s.interim_dir)
    build_corpus([s.interim_dir / f"{c}_train.parquet" for c in cats], s.processed_dir,
                 phrase_min_count=1000, workers=1)
    train(s.processed_dir / "corpus.txt", s.processed_dir / "phrases.pkl", s.models_dir / "tiny",
          vector_size=24, window=4, min_count=1, epochs=30, negative=5, workers=1)
    build_index(s.interim_dir, cats, s.models_dir / "tiny", s.index_dir, workers=1, bm25_min_df=1)
    return s


@pytest.fixture(scope="session")
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture()
def empty_client(tmp_path):
    s = Settings(data_dir=tmp_path / "d", artifacts_dir=tmp_path / "a", index_name="missing")
    with TestClient(create_app(s)) as c:
        yield c
