"""Runs the agent with no interface at all: the "remove the chat window and it still works" test.

  set GEMINI_API_KEY=...   (or put it in .streamlit/secrets.toml)
  uv run --no-project --python 3.11 --with-requirements requirements.txt python run_agent.py
  uv run ... python run_agent.py --goal "حقق في حالة المريض P-002 فقط" --data path/to/folder

It loads the files, runs the goal, and prints the proposals. Nothing is executed: approval
still happens in the pharmacist page (or with --approve-all for an automated test).
"""
import argparse, datetime as dt, json, os, sys
from agent import actions, agent, ingest, store

p = argparse.ArgumentParser()
p.add_argument("--goal", default="راجع سجلات الصرف كلها، واكشف من انقطع وحقق في السبب، ثم توقع كميات الشهر القادم وجهز مسودة الطلبية.")
p.add_argument("--data", default=os.path.join(os.path.dirname(__file__), "data", "demo"))
p.add_argument("--date", default="2026-12-08")
p.add_argument("--db", default="outputs/cli.db")
p.add_argument("--approve-all", action="store_true", help="test only: approve every proposal and build the outputs")
a = p.parse_args()
sys.stdout.reconfigure(encoding="utf-8")

con = store.connect(a.db)
store.reset(con)
for name in sorted(os.listdir(a.data)):
    store.load(con, ingest.ingest(os.path.join(a.data, name), name), name)
run = agent.Run(con, dt.date.fromisoformat(a.date), on_step=lambda s, who, tool, args, res: print(f"{s:3}. {who}: {tool}"))
print("\nsummary:", run.plan(a.goal))
for c in store.rows(con, "SELECT case_id, patient, classification, cause, evidence_id, action, status FROM cases WHERE run_id=?", (run.id,)):
    print(json.dumps(c, ensure_ascii=False))
    if a.approve_all:
        actions.decide(con, c["case_id"], "approve", "approve-all test run")
if a.approve_all:
    print("outputs:", actions.build_outputs(con, run.id, "outputs"))
