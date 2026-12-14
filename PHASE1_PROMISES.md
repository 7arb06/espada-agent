# Phase 1 promises vs. what is built

Every promise from our phase 1 proposal, its status and the evidence. Problem and track are unchanged:
chronic-treatment dispensing gaps, Pharmacy & Medicine track.

Status: ✅ done · 🟡 partly done · ⏳ planned before 15/12 · ❌ not done (stated in the technical description)

## Section 4: agent workflow
| Promise | Status | Evidence |
|---|---|---|
| Goal: "review dispensing records and prepare the follow-up plan and next month's quantities" | ✅ | Goal presets in tab ②; `run_agent.py` |
| Input: start of month | 🟡 | Run on demand or by scheduling `run_agent.py`; no built-in monthly timer |
| Input: a new file arrives | 🟡 | Upload in tab ①, then run; not triggered automatically |
| Input: a call result is recorded | ✅ | Tab ③ "record call result" re-investigates that patient |
| Loop: plan → choose tool → read result → re-plan; order changes by case | ✅ | Trace in tab ②; `outputs/evaluation.json` |
| Step: unify files | 🟡 | Deterministic reader: exact header names, then a keyword inside the header (tested on unseen headers such as "Patient No", "Date Given", "Call result"), tolerant of unquoted commas; manual mapping for the rest. Unknown drug names: the agent chooses to call the external RxNav service (`check_drug_names`) and proposes unification for approval; column mapping is not chosen by the language model |
| Step: detect gaps from the recorded interval and 12-month pattern | ✅ | `analysis.detect_gaps`; `tests/test_core.py` |
| Step: investigate the cause, choose which source to open first and when to stop | ✅ | `agent.Run.investigate`; trace |
| Step: classify (documented cause / record conflict / unknown) | ✅ | `agent.guard` |
| Step: forecast quantities, excluding stopped or transferred patients | ✅ | `analysis.forecast`; `tests/test_hardening.py::test_approved_order_excludes_paused_patients` |
| Step: propose action; priority by gap length and the facility threshold (3 months in Karak), not disease severity | ✅ | Threshold setting in tab ②; queue sorted in tab ③ |
| Stop when evidence is enough; without evidence write "cause unknown" | ✅ | `tests/test_agent.py` |
| Proposed actions: alert, pharmacist call, record correction, follow-up report, order draft | ✅ | `actions.py`; tab ③ |
| Approval: approve / edit / reject; nothing runs before approval | ✅ | `actions.decide`, `actions.execute`; `tests/test_actions.py` |
| Shown at approval: patient code, product, gap length, evidence and source, what is unknown, message or order text | ✅ | Approval card in tab ③ |
| Decision and its time are recorded | ✅ | `decisions` table; tab ④ |
| Action: send alert (email) | 🟡 | Code works and is capped per session; needs an SMTP account in the host secrets |
| Action: update record, issue order, create PDF report | ✅ | Tab ④ downloads and actions log |
| Example P-001 (documented doctor deferral, no alert) | ✅ | Demo data |
| Example P-002 (no note, second record, call log empty, unknown, pharmacist call) | ✅ | Demo data |
| Limits: no treatment advice, dose, substitute or form; no deciding to delay or resume | ✅ | Not in any tool; prompts; guards |
| Limits: no dispensing, no prescription; no send, edit or order without approval | ✅ | `actions.NotApproved` gate; tests |
| Limits: no guessing the cause, no filling missing data; messages are administrative only | ✅ | Quote and date guards; fixed reminder text `actions.REMINDER` |

## Section 5: data
| Promise | Status | Evidence |
|---|---|---|
| Synthetic: 40 patient codes, 3 treatments, 12 months | ✅ | `tools/generate_demo_data.py`, `data/demo/` |
| Excel like the paper sheet; CSV for system report, notes, calls | ✅ | `data/demo/` |
| Deliberately messy: missing rows, mixed date formats, product-name variants | ✅ | 21 reported issues on load, none guessed |
| No real names, national numbers or phones; interview cases not copied | ✅ | Data files |
| NHS SCMD, CSV, 12 months (4/2025 to 3/2026), 3 products, no patient data | ✅ | `data/open/`, `tools/build_nhs_extract.py` |

## Section 6: implementation plan
| Promise | Status | Evidence |
|---|---|---|
| Python, Gemini API, SQLite, pandas, Streamlit, SMTP, PDF tool | ✅ | `requirements.txt`; plus the public RxNav drug-name service (`agent/rxnav.py`) |
| Code, not the language model, does calculations and forecasting | ✅ | `analysis.py` |
| Code blocks execution tools before approval | ✅ | `actions.execute` |
| Roles of members 1 to 4 | ✅ | Header of each module |
| Out of scope: paper-image reading, hospital integration, SMS and WhatsApp | ✅ | Not built, as planned |
| Monthly cost about $10 | ✅ | Measured on the same basis (500 cases/month + the $6 server): about $7/month; the language model is about $0.91 of it, because a case uses ≈4.4k input + 0.2k output tokens, not the 10k + 2k estimated. `TECHNICAL.md` §6, `outputs/evaluation.json` |

## Section 7: impact targets (targets, measured on the prototype)
| Target | Status | Evidence |
|---|---|---|
| Time to prepare the follow-up list cut by 50% (manual vs. agent, 40 records) | ⏳ | Needs a timed manual run by a team member |
| Gap detection ≥ 90% of planted gaps | ✅ | 12/12 detected; `tests/test_core.py` |
| 100% of shown causes cite their source | ✅ | Guard rejects any cause without a read record |
| Zero actions without approval | ✅ | `tests/test_actions.py` |
| Forecast error below last-month repetition (last 3 months of SCMD) | ✅ | `tools/backtest_nhs.py`: the app's method (6-month average) 18.6% vs 24.4%, on 362 hospital-product series |
