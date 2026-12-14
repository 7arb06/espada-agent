# Phase 2 checklist (deadline 15/12/2026 23:59 Amman)

Status: ✅ done · ⏳ still to do (by the team)

## Six required deliverables
- ⏳ 1. Working model: hosted link (Streamlit Community Cloud) + local run instructions (local instructions ✅ in README)
- ⏳ 2. Code repo with access for the jury (public GitHub repo)
- ✅ 3. README: requirements, steps, ready demo inputs, the case to try first, screenshots (`README.md`)
- ✅ 4. Technical description, max 2 pages: architecture, tools, LLM and why, approval point, done / not done, measured monthly cost (`TECHNICAL.md`)
- ✅ 5. Data source statement: synthetic data, NHS open data (OGL v3.0), RxNav (NLM attribution) (`DATA_SOURCES.md`)
- ⏳ 6. Video, max 10 min, real screen recording of a full case including the approval

## Scoring evidence
- ⏳ Runs from the instructions without the team (10): to be tested by a member who did not build it, from the README alone
- ✅ Full path input -> action (10): files -> detection -> investigation -> approval -> status / record / order / PDF
- ✅ Stable on repeat runs (6): `outputs/evaluation.json`, zero unsupported causes
- ✅ Handles bad input without crashing (4): reader reports issues, manual mapping, validation, duplicate-file guard
- ✅ Agent splits the goal by itself, visible trace (8): live stage tracker + full trace
- ✅ Real calls to two external tools (7): Gemini API on every run; RxNav whenever the data has a drug name the reader does not know (the demo data has one, used by the full monthly plan); SMTP email once its account is set in the host secrets
- ✅ Real action with checkable effect (6): actions log, patient statuses, corrected records, files
- ✅ Approval point executed, rejecting does nothing (4): `tests/test_actions.py`
- ✅ Unseen input handled: upload + add one record (quick check, 10)
- ⏳ Every member can explain their part (quick check)
- ✅ No keys in code, no real personal data

## Disqualifiers to avoid
- ✅ Not slides or an empty UI
- ✅ No tools returning fixed results
- ⏳ Not tied to one member's machine: confirm once hosted and run by another member
- ✅ No real personal data, no keys in the repo (`secrets.toml` is in `.gitignore`)
- ✅ Problem and track unchanged from phase 1
- ⏳ Paid Gemini key before judging: the free tier returns 429/503 under load
