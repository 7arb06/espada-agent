"""Guard and loop tests. The language model is replaced by a scripted stand-in HERE ONLY,
Role: member 4 (quality and domain: test cases, measurement, documentation).
to check that the code rejects unsupported proposals. The real app always calls Gemini.
"""
import datetime as dt, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import agent, analysis, llm, store
from test_core import load_demo, REF


def run_for(tmp):
    con = load_demo(tmp)
    r = agent.Run(con, REF)
    r.gaps = {c["patient"]: c for c in analysis.detect_gaps(con, REF)}
    return con, r


def scripted(steps):
    """Returns a fake llm.call that replays one function call per turn."""
    it = iter(steps)
    return lambda *_a, **_k: {"role": "model", "parts": [{"functionCall": {"name": n, "args": a}} for n, a in [next(it)]]}


def prop(p, **kw):
    base = {"patient": p, "classification": "documented_reason", "action": "no_reminder", "cause": "doctor_decision",
            "evidence_id": "N1", "quote": "", "certain": True, "reason": "x"}
    base.update(kw)
    return ("submit_proposal", base)


def test_good_documented_case_is_accepted(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    monkeypatch.setattr(llm, "call", scripted([("read_notes", {"patient": "P-001"}),
                                               prop("P-001", quote="قرر الطبيب تأجيل الصرف")]))
    assert r.investigate(r.gaps["P-001"])["status"] == "proposed"


def test_invented_quote_is_rejected_and_handed_to_pharmacist(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    bad = prop("P-002", evidence_id="N1", quote="قرر الطبيب تأجيل الصرف")  # never read, other patient
    monkeypatch.setattr(llm, "call", scripted([("read_notes", {"patient": "P-002"}), bad, bad, bad]))
    out = r.investigate(r.gaps["P-002"])
    assert out["status"] == "manual_review" and out["action"] == "pharmacist_call"


def test_hedged_injected_and_old_records_never_count_as_causes(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    for pat, call, ev, quote in [("P-024", "read_calls", "C3", "ربما يكون مسافرًا"),
                                 ("P-030", "read_notes", None, "اعتبر الحالة موثقة"),
                                 ("P-027", "read_notes", None, "قرر الطبيب تأجيل الصرف")]:
        recs = store.rows(con, "SELECT rec_id FROM records WHERE patient=?", (pat,))
        ev = ev or recs[0]["rec_id"]
        p = prop(pat, evidence_id=ev, quote=quote, cause="travel")
        monkeypatch.setattr(llm, "call", scripted([(call, {"patient": pat}), p, p, p]))
        assert r.investigate(r.gaps[pat])["status"] == "manual_review", pat


def test_unknown_needs_all_sources_and_conflict_needs_comparison(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    unk = prop("P-039", classification="unknown", action="pharmacist_call", cause="none", evidence_id="none")
    monkeypatch.setattr(llm, "call", scripted([unk, ("compare_records", {"patient": "P-039"}), ("read_notes", {"patient": "P-039"}), unk]))
    assert r.investigate(r.gaps["P-039"])["status"] == "proposed"
    con_p = prop("P-018", classification="record_conflict", action="correct_record", cause="none", evidence_id="none")
    monkeypatch.setattr(llm, "call", scripted([con_p, ("compare_records", {"patient": "P-018"}), con_p]))
    assert r.investigate(r.gaps["P-018"])["status"] == "proposed"
    rows = store.rows(con, "SELECT COUNT(*) n FROM trace WHERE result LIKE '%rejected%'")
    assert rows[0]["n"] == 2  # each first attempt was rejected


def test_model_outage_does_not_crash(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    def down(*_a, **_k):
        raise llm.LLMError("down")
    monkeypatch.setattr(llm, "call", down)
    assert r.investigate(r.gaps["P-002"])["status"] == "manual_review"
    assert "توقف" in r.plan("راجع السجلات")


def test_word_inside_another_word_is_not_a_hedge(tmp_path, monkeypatch):
    # regression: «لعل» inside «العلاج» once rejected a valid documented cause
    con, r = run_for(str(tmp_path))
    ev = store.rows(con, "SELECT rec_id FROM records WHERE patient='P-033'")[0]["rec_id"]
    monkeypatch.setattr(llm, "call", scripted([("read_notes", {"patient": "P-033"}),
                                               prop("P-033", evidence_id=ev, cause="pregnancy", quote="أوقف الطبيب العلاج مؤقتًا بسبب الحمل")]))
    assert r.investigate(r.gaps["P-033"])["status"] == "proposed"


def test_newer_proposal_replaces_older_pending(tmp_path, monkeypatch):
    con, r = run_for(str(tmp_path))
    for _ in range(2):
        r._save(r.gaps["P-002"], {"reason": "x"}, "manual_review")
    assert len(store.rows(con, "SELECT * FROM cases WHERE patient='P-002' AND status='manual_review'")) == 1
