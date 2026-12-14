"""Unseen-input and approval-point checks added after the phase 1 promise audit.
Role: member 4 (quality and domain: test cases, measurement, documentation).
"""
import datetime as dt, io, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pandas as pd
from agent import actions, agent, analysis, ingest, store
from test_agent import run_for, scripted, prop
from agent import llm


def test_patient_codes_written_differently_match():
    assert {ingest.norm_patient(x) for x in ["P-002", "p-2", "P002", "P 002", "p_02"]} == {"P-002"}


def test_brand_and_unknown_drugs_are_kept():
    assert ingest.canonical_drug("HUMIRA 40") == "Adalimumab 40mg pen"
    assert ingest.canonical_drug("Remicade 100") == "Infliximab 100mg vial"
    assert ingest.canonical_drug("Ustekinumab 90mg") == "Ustekinumab 90mg"
    assert ingest.canonical_drug("") is None


def test_excel_with_real_date_headers_is_read():
    buf = io.BytesIO()
    pd.DataFrame({"Patient": ["P-050"], "Drug": ["humira"], dt.datetime(2026, 9, 1): ["2026-09-05"],
                  dt.datetime(2026, 10, 1): [""], dt.datetime(2026, 11, 1): [""]}).to_excel(buf, index=False)
    r = ingest.ingest(buf.getvalue(), "new.xlsx")
    assert r["kind"] == "paper" and r["dispenses"][0]["drug"] == "Adalimumab 40mg pen"


def test_manual_mapping_reads_unrecognised_columns():
    csv = "Who,Med,When,N\np-7,enbrel,05/10/2026,4\n".encode()
    assert ingest.ingest(csv, "x.csv")["kind"] is None
    r = ingest.ingest(csv, "x.csv", mapping={"kind": "dispense", "roles": {"patient": "Who", "drug": "Med", "date": "When", "qty": "N"}})
    assert r["dispenses"][0]["patient"] == "P-007" and r["dispenses"][0]["drug"] == "Etanercept 50mg pen"


def test_hedges_with_prefixes_and_dialect_are_caught():
    for t in ["وربما سافر", "يمكن مسافر", "ممكن انتقل", "قد يكون توفي", "مش متأكد إنه انتقل", "probably moved"]:
        assert re.search(agent.HEDGE, t, re.I), t
    for t in ["أوقف الطبيب العلاج مؤقتًا بسبب الحمل.", "انتقل لمتابعة علاجه في مستشفى آخر"]:
        assert not re.search(agent.HEDGE, t, re.I), t


def test_quote_with_different_tashkeel_and_alef_is_accepted(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    monkeypatch.setattr(llm, "call", scripted([("read_notes", {"patient": "p-1"}),
                                               prop("P-001", quote="قرّر الطبيب تاجيل الصرف")]))
    assert r.investigate(r.gaps["P-001"])["status"] == "proposed"


def test_note_dated_after_review_date_is_accepted(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    today = dt.date.today().isoformat()
    store.write(con, "INSERT INTO records VALUES(?,?,?,?,?)", ("N-new", "P-002", "note", today, "أفادت العائلة أن المريض انتقل إلى مستشفى آخر."))
    monkeypatch.setattr(llm, "call", scripted([("read_notes", {"patient": "P-002"}),
                                               prop("P-002", evidence_id="N-new", cause="transferred", quote="المريض انتقل إلى مستشفى آخر")]))
    assert r.investigate(r.gaps["P-002"])["status"] == "proposed"


def test_pharmacist_can_edit_action_and_reminder_is_recorded(tmp_path):
    con, r = run_for(str(tmp_path))
    r._save(r.gaps["P-002"], {"reason": "x"}, "manual_review")
    cid = store.rows(con, "SELECT case_id FROM cases")[0]["case_id"]
    out = actions.decide(con, cid, "approve", new_action="send_reminder")
    assert "غير مضبوطة" in out["result"]
    assert "عدّل الصيدلي" in store.rows(con, "SELECT comment FROM decisions")[0]["comment"]


def test_approved_order_excludes_paused_patients(tmp_path):
    con, r = run_for(str(tmp_path))
    r._plan_tool("draft_order", {})
    before = {x["drug"]: x["forecast_units"] for x in analysis.forecast(con, r.ref)}
    store.write(con, "INSERT INTO patient_status VALUES('P-001','paused','',?)", (store.now(),))
    oid = store.rows(con, "SELECT case_id FROM cases WHERE kind='order'")[0]["case_id"]
    actions.decide(con, oid, "approve")
    import json
    after = {x["drug"]: x["forecast_units"] for x in json.loads(store.rows(con, "SELECT detail FROM cases WHERE case_id=?", (oid,))[0]["detail"])}
    assert after["Adalimumab 40mg pen"] < before["Adalimumab 40mg pen"]


def test_adherence_report_pdf(tmp_path):
    con, r = run_for(str(tmp_path))
    p = actions.adherence_report(con, "P-001", str(tmp_path))
    assert os.path.getsize(p) > 1000


def test_reminder_not_allowed_once_gap_reaches_threshold(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    rem = prop("P-002", classification="unknown", action="send_reminder", cause="none", evidence_id="none")
    call = dict(rem[1], action="pharmacist_call")
    monkeypatch.setattr(llm, "call", scripted([("compare_records", {"patient": "P-002"}), rem, ("submit_proposal", call)]))
    out = r.investigate(r.gaps["P-002"])   # P-002 is 3 months out, threshold 3
    assert out["action"] == "pharmacist_call"


def test_unlisted_headers_are_recognised_by_keyword():
    from agent import ingest
    m = ingest.map_columns(["Patient No", "Medicine", "Date Given", "Units"])
    assert m == {"patient": "Patient No", "drug": "Medicine", "date": "Date Given", "qty": "Units"}
    m = ingest.map_columns(["Patient", "Call date", "Call result"])
    assert m["text"] == "Call result" and m["date"] == "Call date" and m["patient"] == "Patient"
    m = ingest.map_columns(["رقم الملف", "اسم الدواء", "تاريخ الاستلام", "العدد"])
    assert set(m) == {"patient", "drug", "date", "qty"}
