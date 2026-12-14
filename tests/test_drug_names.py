"""The external drug-name tool. RxNav is replaced by a stand-in here so the tests run offline;
Role: member 4 (quality and domain: test cases, measurement, documentation).
the app always calls the real service."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import actions, analysis, rxnav, store
from test_agent import run_for
from test_core import REF

HADLIMA = {"query": "Hadlima 40mg pen", "found": True, "matched": "Hadlima", "rxcui": "2640296",
           "ingredients": ["adalimumab"], "link": rxnav.LINK + "2640296"}


def test_unknown_brand_splits_the_forecast_until_unified(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    assert "Hadlima 40mg pen" in r._unknown_drugs()
    assert "Hadlima 40mg pen" in {f["drug"] for f in analysis.forecast(con, REF)}  # counted as a 4th product

    monkeypatch.setattr(rxnav, "lookup", lambda name, timeout=15: HADLIMA)
    out = r._check_drug_names()
    assert out["results"][0]["same_as"] == "Adalimumab 40mg pen"
    case = store.rows(con, "SELECT * FROM cases WHERE kind='drug_name'")[0]
    assert case["status"] == "proposed" and case["patient"] == "P-013"
    assert "Hadlima 40mg pen" in {f["drug"] for f in analysis.forecast(con, REF)}  # nothing changes before approval

    actions.decide(con, case["case_id"], "approve")
    assert "Hadlima 40mg pen" not in {f["drug"] for f in analysis.forecast(con, REF)}
    assert not store.rows(con, "SELECT 1 FROM dispenses WHERE drug='Hadlima 40mg pen'")
    assert [g["patient"] for g in analysis.detect_gaps(con, REF)] == sorted(json.load(open(
        os.path.join(os.path.dirname(__file__), "ground_truth.json"), encoding="utf-8"))["gap_patients"])


def test_no_match_or_no_network_changes_nothing(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    monkeypatch.setattr(rxnav, "lookup", lambda name, timeout=15: {"query": name, "found": False})
    assert r._check_drug_names()["results"][0]["same_as"] is None

    def down(name, timeout=15):
        raise rxnav.LookupError_("تعذر الوصول إلى RxNav: URLError")
    monkeypatch.setattr(rxnav, "lookup", down)
    assert "تعذر" in r._check_drug_names()["results"][0]["error"]
    assert not store.rows(con, "SELECT 1 FROM cases WHERE kind='drug_name'")


def test_a_different_ingredient_is_not_unified(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    monkeypatch.setattr(rxnav, "lookup", lambda name, timeout=15: {**HADLIMA, "ingredients": ["tocilizumab"]})
    assert r._check_drug_names()["results"][0]["same_as"] is None
    assert not store.rows(con, "SELECT 1 FROM cases WHERE kind='drug_name'")


def test_brand_match_must_look_like_the_query():
    assert rxnav._brand("Hadlima 40mg pen") == "hadlima"
