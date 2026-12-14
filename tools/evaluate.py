"""Stability and accuracy evidence: runs the full goal N times on the demo data and scores each run
Role: member 4 (quality and domain: test cases, measurement, documentation).
against tests/ground_truth.json (which the app never reads).

  uv run --no-project --python 3.11 --with-requirements requirements.txt python tools/evaluate.py --runs 3
"""
import argparse, datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent import agent, ingest, llm, store

ROOT = os.path.join(os.path.dirname(__file__), "..")
p = argparse.ArgumentParser(); p.add_argument("--runs", type=int, default=3); a = p.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
key = json.load(open(os.path.join(ROOT, "tests", "ground_truth.json"), encoding="utf-8"))["gap_patients"]
results = []
for i in range(a.runs):
    con = store.connect(os.path.join(ROOT, "outputs", f"eval_{i}.db")); store.reset(con)
    for n in sorted(os.listdir(os.path.join(ROOT, "data", "demo"))):
        store.load(con, ingest.ingest(os.path.join(ROOT, "data", "demo", n), n), n)
    t0, before = time.time(), dict(llm.USAGE)
    run = agent.Run(con, dt.date(2026, 12, 8))
    run.plan("راجع سجلات الصرف كلها، واكشف من انقطع وحقق في السبب، ثم توقع كميات الشهر القادم وجهز مسودة الطلبية.")
    secs = time.time() - t0
    got = {c["patient"]: c for c in store.rows(con, "SELECT * FROM cases WHERE run_id=? AND kind<>'order'", (run.id,))}
    ok = sum(1 for p, k in key.items() if p in got and got[p]["classification"] == k["classification"]
             and (k["evidence_id"] is None or got[p]["evidence_id"] == k["evidence_id"]))
    unsupported = sum(1 for p, c in got.items() if c["classification"] == "documented_reason" and key.get(p, {}).get("classification") != "documented_reason")
    manual = sum(1 for c in got.values() if c["status"] == "manual_review")
    order = len(store.rows(con, "SELECT 1 FROM cases WHERE run_id=? AND kind='order'", (run.id,)))
    results.append({"run": i + 1, "correct": f"{ok}/{len(key)}", "unsupported_causes": unsupported,
                    "manual_review": manual, "order_draft": order, "seconds": round(secs),
                    "llm_calls": llm.USAGE["calls"] - before["calls"], "input_tokens": llm.USAGE["input_tokens"] - before["input_tokens"],
                    "output_tokens": llm.USAGE["output_tokens"] - before["output_tokens"]})
    print(results[-1], flush=True)
json.dump(results, open(os.path.join(ROOT, "outputs", "evaluation.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
