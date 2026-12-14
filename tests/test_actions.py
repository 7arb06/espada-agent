"""Role: member 4 (quality and domain: test cases, measurement, documentation)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import actions, store
from test_agent import run_for, scripted, prop
from agent import llm


def _case(tmp, monkeypatch, pat="P-007"):
    con, r = run_for(tmp)
    monkeypatch.setattr(llm, "call", scripted([("read_calls", {"patient": pat}),
                                               prop(pat, evidence_id="C1", cause="transferred", quote="انتقل لمتابعة علاجه في مستشفى آخر")]))
    r.investigate(r.gaps[pat])
    return con, r, store.rows(con, "SELECT case_id FROM cases")[0]["case_id"]


def test_execution_is_blocked_without_approval(tmp_path, monkeypatch):
    con, r, cid = _case(str(tmp_path), monkeypatch)
    with pytest.raises(actions.NotApproved):
        actions.execute(con, cid)


def test_reject_changes_nothing(tmp_path, monkeypatch):
    con, r, cid = _case(str(tmp_path), monkeypatch)
    actions.decide(con, cid, "reject")
    assert not store.rows(con, "SELECT * FROM patient_status") and not store.rows(con, "SELECT * FROM actions")


def test_approve_updates_status_and_builds_pdf(tmp_path, monkeypatch):
    con, r, cid = _case(str(tmp_path), monkeypatch)
    actions.decide(con, cid, "approve")
    assert store.rows(con, "SELECT status FROM patient_status WHERE patient='P-007'")[0]["status"] == "transferred"
    files = actions.build_outputs(con, r.id, str(tmp_path / "out"))
    assert files[-1].endswith(".pdf") and os.path.getsize(files[-1]) > 1000
    assert "غير مضبوطة" in actions.send_report(con, r.id, files)


def test_second_click_does_not_run_the_action_again(tmp_path, monkeypatch):
    con, r, cid = _case(str(tmp_path), monkeypatch)
    actions.decide(con, cid, "approve")
    again = actions.decide(con, cid, "approve")
    assert "سبق" in again["result"]
    assert len(store.rows(con, "SELECT * FROM actions")) == 1 and len(store.rows(con, "SELECT * FROM decisions")) == 1
    assert "سبق" in actions.decide(con, cid, "reject")["result"]  # an executed action cannot be undone by a late reject


def test_pdf_dates_keep_their_order():
    assert actions._pdf_dates("التاريخ: 2026-11-05، الشهر 2026-10، المريض P-002") == "التاريخ: 05/11/2026، الشهر 10/2026، المريض P-002"
