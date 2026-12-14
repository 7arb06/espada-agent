"""Checks readers and gap detection against the separate answer key (no language model involved).
Role: member 4 (quality and domain: test cases, measurement, documentation).

  uv run --with pandas --with openpyxl --with pytest python -m pytest tests -q
"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import ingest, store, analysis

ROOT = os.path.join(os.path.dirname(__file__), "..")
DEMO = os.path.join(ROOT, "data", "demo")
REF = dt.date(2026, 12, 8)


def load_demo(tmp):
    con = store.connect(os.path.join(tmp, "t.db"))
    for name in sorted(os.listdir(DEMO)):
        store.load(con, ingest.ingest(os.path.join(DEMO, name), name), name)
    return con


def test_messy_files_are_read_with_issues_reported(tmp_path):
    con = load_demo(str(tmp_path))
    assert store.rows(con, "SELECT COUNT(*) n FROM dispenses WHERE source='paper'")[0]["n"] > 200
    assert store.rows(con, "SELECT COUNT(*) n FROM dispenses WHERE source='system'")[0]["n"] > 300
    problems = " ".join(r["problem"] for r in store.rows(con, "SELECT problem FROM issues"))
    assert "الكمية ناقصة" in problems and "دواء" in problems and "بلا نص" in problems


def test_every_answer_key_case_is_detected_and_nothing_else(tmp_path):
    con = load_demo(str(tmp_path))
    key = json.load(open(os.path.join(ROOT, "tests", "ground_truth.json"), encoding="utf-8"))["gap_patients"]
    found = {c["patient"]: c["kind"] for c in analysis.detect_gaps(con, REF)}
    assert set(found) == set(key), (set(found) ^ set(key))
    for p, k in key.items():
        assert (found[p] == "conflict") == (k["classification"] == "record_conflict"), p


def test_new_uploaded_file_changes_results(tmp_path):
    con = load_demo(str(tmp_path))
    kinds = lambda: {c["patient"]: c["kind"] for c in analysis.detect_gaps(con, REF)}
    assert kinds()["P-002"] == "gap"
    csv = "PatientID,Item,DispDate,Qty\nP-002,etanercept 50 mg pen,2026-11-20,4\n".encode()
    store.load(con, ingest.ingest(csv, "new.csv"), "new.csv")
    assert kinds()["P-002"] == "conflict"  # dispensed in the system, still blank on paper


def test_garbage_file_does_not_crash():
    r = ingest.ingest(b"\x00\x01garbage", "bad.xlsx")
    assert r["issues"] and not r["dispenses"]
    r = ingest.ingest("a,b\n1,2\n".encode(), "x.csv")
    assert "لم أتعرف" in r["issues"][0]["problem"]


def test_forecast_excludes_inactive(tmp_path):
    con = load_demo(str(tmp_path))
    f1 = {f["drug"]: f for f in analysis.forecast(con, REF)}
    con.execute("INSERT INTO patient_status VALUES('P-011','deceased','',?)", (store.now(),)); con.commit()
    f2 = {f["drug"]: f for f in analysis.forecast(con, REF)}
    drug = [d for d in f1 if "P-011" in f2[d]["excluded_patients"]][0]
    assert f2[drug]["forecast_units"] < f1[drug]["forecast_units"]
