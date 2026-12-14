"""Arabic and English: every text exists in both, and switching the language never changes data.
Role: member 4 (quality and domain: test cases, measurement, documentation).
"""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import actions, agent, llm, store
from agent.i18n import T, t
from test_actions import _case

ROOT = os.path.join(os.path.dirname(__file__), "..")
ARABIC = re.compile(r"[؀-ۿ]")


def test_every_text_exists_in_both_languages():
    for key, (ar, en) in T.items():
        assert ar and en, key
        if isinstance(en, str):
            assert not ARABIC.search(en), f"Arabic letters in the English text of {key}"
            assert set(re.findall(r"{(\w+)}", ar)) == set(re.findall(r"{(\w+)}", en)), f"placeholders differ in {key}"


def test_every_key_the_code_uses_exists():
    src = "".join(open(os.path.join(ROOT, p), encoding="utf-8").read() for p in ("app.py", "agent/actions.py", "agent/agent.py"))
    used = set(re.findall(r"\btx?\(\s*[\"']([a-z_]+)[\"']", src))
    assert used and not used - set(T), used - set(T)


def test_english_actions_and_reports(tmp_path, monkeypatch):
    con, r, cid = _case(str(tmp_path), monkeypatch)
    out = actions.decide(con, cid, "approve", lang="en")
    assert out["result"] == t("r_status", "en", s="transferred")
    assert store.rows(con, "SELECT status FROM patient_status WHERE patient='P-007'")[0]["status"] == "transferred"  # codes stay English
    files = actions.build_outputs(con, r.id, str(tmp_path / "out"), lang="en")
    assert os.path.getsize(files[-1]) > 1000
    assert os.path.getsize(actions.adherence_report(con, "P-007", str(tmp_path / "out"), lang="en")) > 1000
    assert actions.send_report(con, r.id, files, lang="en").startswith("Not sent")
    assert actions.decide(con, cid, "approve", lang="en")["result"] == t("r_already", "en")


def test_agent_is_told_the_language(tmp_path, monkeypatch):
    seen = []
    def fake(system, contents, decl, **_):
        seen.append(system)
        return {"role": "model", "parts": [{"functionCall": {"name": "finish", "args": {"summary": "done"}}}]}
    monkeypatch.setattr(llm, "call", fake)
    from test_core import load_demo, REF
    con = load_demo(str(tmp_path))
    agent.Run(con, REF, lang="en").plan("goal")
    agent.Run(con, REF, lang="ar").plan("goal")
    assert "الإنجليزية" in seen[0] and "بالعربية" in seen[1]


def test_every_reader_problem_has_an_english_text(tmp_path):
    from agent.i18n import issue_text
    from test_core import load_demo
    con = load_demo(str(tmp_path))
    problems = [r["problem"] for r in store.rows(con, "SELECT problem FROM issues")]
    problems += ["تعذرت قراءة الملف: x", "لم أتعرف على الأعمدة: a, b", "اسم الدواء ناقص", "سجل بلا نص"]
    for p in problems:
        assert not ARABIC.search(issue_text(p, "en").split(":")[0]), p
