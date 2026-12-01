from pipeline.label_queries import assign_splits, is_relevant


def prod(title, category="Appliances", path=""):
    return {"title": title, "category": category, "categories": path}


def test_all_groups_must_match_and_prefix_terms():
    spec = {"category": "All_Beauty", "match": [["moistur*", "cream"], ["oily", "oil free"]]}
    assert is_relevant(spec, prod("Oil-Free Moisturizing Gel", "All_Beauty"))
    assert not is_relevant(spec, prod("Rich Moisturizing Cream for Dry Skin", "All_Beauty"))


def test_phrases_match_with_hyphens_and_whole_words_only():
    spec = {"category": "Appliances", "match": [["ice maker"]]}
    assert is_relevant(spec, prod("Portable Ice-Maker 26 lbs"))
    assert not is_relevant(spec, prod("Nice makers kit"))


def test_no_parts_and_exclude():
    spec = {"category": "Appliances", "match": [["dishwasher"], ["countertop"]], "no_parts": True, "accessory_check": True}
    assert is_relevant(spec, prod("Countertop Dishwasher 6 Place Settings", path="Appliances › Dishwashers › Countertop Dishwashers"))
    assert not is_relevant(spec, prod("Countertop Dishwasher Faucet Adapter", path="Appliances › Parts & Accessories › Dishwasher Parts & Accessories"))
    assert not is_relevant(spec, prod("Replacement rack for countertop dishwasher"))
    # a whole appliance misfiled under a parts category is still the appliance
    assert is_relevant(spec, prod("Countertop Dishwasher, Portable", path="Appliances › Parts & Accessories › Dishwasher Parts & Accessories"))
    spec2 = {"category": "Appliances", "match": [["frother"]], "exclude": ["pitcher"]}
    assert not is_relevant(spec2, prod("Milk Frothing Pitcher for frother"))


def test_leaf_category_and_wrong_category():
    spec = {"category": "Video_Games", "match": [["leaf:games"], ["racing"]]}
    game = prod("Forza Racing Edition", "Video_Games", "Video Games › Xbox One › Games")
    wheel = prod("Racing Wheel", "Video_Games", "Video Games › Xbox One › Accessories")
    assert is_relevant(spec, game) and not is_relevant(spec, wheel)
    assert not is_relevant(spec, prod("Racing Game", "Appliances", "Games"))


def test_numeric_terms_from_yaml():
    spec = {"category": "Video_Games", "match": [["headset"], [7.1]]}
    assert is_relevant(spec, prod("7.1 Surround Gaming Headset", "Video_Games"))


def test_splits_alternate_within_category_and_style():
    specs = [{"category": "A", "style": "k"}, {"category": "A", "style": "k"}, {"category": "A", "style": "p"}]
    assign_splits(specs)
    assert [s["split"] for s in specs] == ["dev", "test", "dev"]


def test_overrides_win_over_rules(tmp_path):
    from pipeline.label_queries import load_overrides
    f = tmp_path / "o.csv"
    f.write_text("query_id,asin,label\nq1,A,relevant\nq1,B,not relevant\n")
    assert load_overrides(f) == {("q1", "A"): True, ("q1", "B"): False}
    assert load_overrides(tmp_path / "missing.csv") == {}


class _FakeService:
    """Minimal stand-in for SearchService: a fixed pool and a product table."""

    def __init__(self):
        import pandas as pd
        self.products = pd.DataFrame([
            {"parent_asin": "A", "title": "Countertop Dishwasher", "category": "Appliances", "categories": ""},
            {"parent_asin": "B", "title": "Dishwasher Rack Wheel", "category": "Appliances", "categories": ""},
            {"parent_asin": "C", "title": "Built-in Dishwasher", "category": "Appliances", "categories": ""},
        ])
        self.row_of = {"A": 0, "B": 1, "C": 2}   # C exists but is never returned by search

    def search(self, query, k, model, with_snippets):
        return {"results": [{"asin": "A"}, {"asin": "B"}]}


def test_review_sample_shows_rule_labels_not_overrides(tmp_path):
    import csv as _csv
    from pipeline.label_queries import build, write_review_sample
    spec = {"id": "q1", "query": "countertop dishwasher", "category": "Appliances", "style": "keyword",
            "split": "dev", "match": [["dishwasher"], ["countertop"]]}
    svc = _FakeService()
    rows = build({"default": svc}, [spec], overrides={("q1", "A"): False, ("q1", "B"): True})
    assert rows[0]["relevant"] == ["B"]          # final labels follow the overrides
    assert rows[0]["rule_relevant"] == ["A"]     # the rule decision is kept separately
    out = tmp_path / "sample.csv"
    write_review_sample(rows, svc, out)
    labels = {r["asin"]: r["rule_label"] for r in _csv.DictReader(open(out))}
    assert labels == {"A": "relevant", "B": "not relevant"}


# ---------- revised rules (judging principle agreed 2026-11-30) ----------
def test_plurals_attached_digits_and_category_path():
    assert is_relevant({"category": "Appliances", "match": [["filter"], ["coffee"]]}, prod("Melitta Disc Coffee Filters"))
    assert is_relevant({"category": "All_Beauty", "match": [["brush*"], ["pcs"]]}, prod("15pcs Makeup Brushes", "All_Beauty"))
    assert is_relevant({"category": "All_Beauty", "match": [["spf"]]}, prod("Sun Essence SPF50+", "All_Beauty"))
    handle = {"category": "Appliances", "match": [["handle"], ["refrigerator", "fridge"]]}
    assert is_relevant(handle, prod("GE WR12X20141 Handle Door", path="Appliances › Parts & Accessories › Refrigerator Parts & Accessories › Handles"))
    # the root category is not evidence: "video games" must not satisfy a "games" requirement
    assert not is_relevant({"category": "Video_Games", "match": [["games"]]}, prod("Racing Wheel", "Video_Games", "Video Games › Accessories"))


def test_soft_groups_are_not_required():
    spec = {"category": "All_Beauty", "match": [["mascara"], ["waterproof"]], "soft": [1]}
    assert is_relevant(spec, prod("Almay Multi-Benefit Mascara, Black", "All_Beauty"))
    assert not is_relevant(spec, prod("Eyelash Curler", "All_Beauty"))


def test_conflicts_count_only_when_the_request_is_not_stated():
    spec = {"category": "Video_Games", "match": [["headset"], ["wireless"]], "soft": [1], "conflicts": ["wired"]}
    assert not is_relevant(spec, prod("Wired Gaming Headset for PS4", "Video_Games"))
    assert is_relevant(spec, prod("Wireless Gaming Headset, wired mode via USB", "Video_Games"))
    assert is_relevant(spec, prod("Gaming Headset with Mic", "Video_Games"))


def test_not_types_use_the_title_head_noun():
    spec = {"category": "All_Beauty", "match": [["brush*"], ["makeup"]], "not_types": ["mat", "cleaner"]}
    assert not is_relevant(spec, prod("Makeup Brush Cleaning Mat, Makeup Brush Cleaner", "All_Beauty"))
    assert is_relevant(spec, prod("Makeup Brush Set with Cleaner Pouch", "All_Beauty"))


def test_accessory_check_skips_the_querys_own_words():
    ctrl = {"category": "Video_Games", "match": [["controller"], ["xbox"]], "accessory_check": True}
    assert not is_relevant(ctrl, prod("Charger for Xbox One Controller Battery Pack", "Video_Games"))
    assert not is_relevant(ctrl, prod("Xbox Controller Charging Station", "Video_Games"))
    assert is_relevant(ctrl, prod("Xbox Controller Compatible with Xbox One, USB cable", "Video_Games"))
    pad = {"category": "Video_Games", "match": [["mouse pad"]], "accessory_check": True}
    assert is_relevant(pad, prod("Extra Large Mouse Pad", "Video_Games"))


def test_repair_queries_reject_whole_appliances():
    spec = {"category": "Appliances", "match": [["lint", "vent kit"], ["dryer"]], "repair": True}
    assert is_relevant(spec, prod("Dryer Lint Screen Filter"))
    assert is_relevant(spec, prod("Indoor Dryer Vent Kit"))
    assert not is_relevant(spec, prod("Portable Clothes Dryer, Ventless, lint filter included"))


# ---------- spot-check fixes (2026-11-30) ----------
def test_type_must_be_confirmed_by_the_title_not_the_path():
    spec = {"category": "Video_Games", "match": [["headset", "headphone*"]]}
    muffs = prod("Adjustable Ear Muffs for Oculus Quest 2", "Video_Games", "Video Games › Virtual Reality › Headsets")
    assert not is_relevant(spec, muffs)
    # context words may still come from the path
    handle = {"category": "Appliances", "match": [["handle"], ["refrigerator"]]}
    assert is_relevant(handle, prod("GE Handle Door", path="Appliances › Refrigerator Parts & Accessories › Handles"))


def test_head_noun_uses_last_occurrence_and_combos():
    fridge = {"category": "Appliances", "match": [["water filter", "filter"], ["refrigerator"]], "repair": True}
    assert is_relevant(fridge, prod("Swift Green Filters SGF-LB60 Replacement Refrigerator Water Filter"))
    washer = {"category": "Appliances", "match": [["washing machine", "washer"]], "not_types": ["dryer"]}
    assert is_relevant(washer, prod("Small Washing Machine Portable Washer and Spin Dryer, Twin Tub"))
    assert not is_relevant(washer, prod("Portable Clothes Dryer for apartment washer"))
    mini = {"category": "Appliances", "match": [["compact refrigerator"]], "not_types": ["freezer"]}
    assert is_relevant(mini, prod("3.2 Cu. Ft. Compact Refrigerator - 2 Door Mini Fridge Chiller and Freezer"))


def test_only_type_words_excuse_accessory_nouns():
    spec = {"category": "Video_Games", "match": [["controller", "gamepad"], ["ergonomic", "grip"]], "soft": [1],
            "accessory_check": True}
    assert not is_relevant(spec, prod("3 Pack Comfort Grip for Switch Joy-Con Controllers", "Video_Games"))
    assert is_relevant(spec, prod("Ergonomic Wireless Controller with Grip", "Video_Games"))


def test_pools_only_grow():
    from pipeline.label_queries import build
    spec = {"id": "q1", "query": "countertop dishwasher", "category": "Appliances", "style": "keyword",
            "split": "dev", "match": [["dishwasher"]]}
    svc = _FakeService()   # its search returns A and B
    rows = build({"default": svc}, [spec], previous={"q1": ["C"]})
    assert rows[0]["judged"] == ["C", "A", "B"]     # C was judged before; search no longer returns it
    assert "C" in rows[0]["relevant"]
