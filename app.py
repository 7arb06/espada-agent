"""Pharmacist page for the chronic-treatment gap agent. There is no chat box: the agent runs on a goal.

  streamlit run app.py
Role: member 3 (interface). Arabic and English: every fixed text comes from agent/i18n.py.
"""
import datetime as dt, hashlib, html, json, os, re, tempfile, uuid
import pandas as pd
import streamlit as st
from agent import actions, agent, analysis, ingest, llm, store
from agent.i18n import issue_text, t

ROOT = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(ROOT, "data", "demo")
NHS = os.path.join(ROOT, "data", "open", "nhs_scmd_3_biologics.csv")
REVIEW_DATE = dt.date(2026, 12, 8)  # the demo data runs from 12/2025 to 11/2026
GOALS = {"g_one": "gt_one", "g_month": "gt_month", "g_order": "gt_order"}
KINDS = {"paper": "kind_paper", "dispense": "kind_dispense", "notes": "kind_notes"}

# ---------- language: kept in the address (?lang=en) like the session, so a refresh keeps it ----------
if "lang" not in st.session_state:
    st.session_state.lang = "en" if st.query_params.get("lang") == "en" else "ar"
L = st.session_state.lang
tx = lambda key, **kw: t(key, L, **kw)
RTL = L == "ar"

st.set_page_config(page_title=tx("title"), page_icon="💊", layout="wide")
CSS = """<style>
:root {--ink:#2E1A1D; --muted:#76615B; --rule:#DCCBB3; --paper:#FFFBF5; --beige:#F4ECDF;
       --wine:#7B1E2E; --wine-soft:#F2DEDF; --wine-light:#C9909A;
       --olive:#53692E; --olive-soft:#E5EAD2; --ochre:#9C620C; --ochre-soft:#F7E5C3;}
.stMain, [data-testid="stPopoverBody"], [data-testid="stToast"] {direction: __DIR__;}
.stMain [data-testid="stMarkdownContainer"], .stMain label, .stMain [data-testid="stCaptionContainer"],
[data-testid="stPopoverBody"] [data-testid="stMarkdownContainer"], [data-testid="stToast"] {text-align: __ALIGN__;}
.stMainBlockContainer {max-width: 1080px; padding-top: 1.4rem;}
.stMain [data-testid="stDataFrame"], .stMain code {direction: ltr;}
.stTabs [data-baseweb="tab-list"] {gap: 1.6rem; border-bottom: 1px solid var(--rule);}
.stTabs [data-baseweb="tab"] p {font-size: 1.02rem; font-weight: 600;}
h3 {font-weight: 600 !important; font-size: 1.15rem !important; margin-top: .6rem;}
.stButton button, .stDownloadButton button, .stFormSubmitButton button {transition: transform .12s ease, box-shadow .12s ease;}
.stButton button:hover, .stDownloadButton button:hover, .stFormSubmitButton button:hover {transform: translateY(-1px); box-shadow: 0 3px 0 var(--rule);}
.stButton button:active, .stFormSubmitButton button:active {transform: translateY(1px); box-shadow: none;}
bdi {unicode-bidi: isolate;}
/* Streamlit draws button groups left-to-right only (corners and shared borders). So the group stays LTR in both
   languages, its options are listed in reverse in Arabic, and only the text inside each button follows the language. */
[data-testid="stButtonGroup"] {direction: ltr;}
/* the upload box's built-in English text, replaced with the page's language */
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p {font-size: 0;}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after {content: "__UP_BTN__"; font-size: .875rem;}
[data-testid="stFileUploaderDropzoneInstructions"] span {font-size: 0;}
[data-testid="stFileUploaderDropzoneInstructions"] span::after {content: "__UP_LIMIT__"; font-size: .8rem;}
[data-testid="stButtonGroup"] button p {direction: __DIR__; unicode-bidi: isolate;}

html, body, .stApp, .stMain {overflow-x: hidden;}  /* a direction switch must never leave a sideways scroll */

/* header */
.brand {display:inline-flex; align-items:center; gap:.55rem; font-size:.85rem; font-weight:600; color:var(--wine);}
.brand-mark {display:inline-flex; gap:2px; align-items:flex-end;}
.brand-mark i {width:5px; height:13px; border-radius:1px; background:var(--wine);}
.brand-mark i.g {background:transparent; border:1px dashed var(--wine-light);}
.hero {display:grid; grid-template-columns:1fr auto; gap:2rem; align-items:end; padding:1.5rem 1.8rem 1.4rem;
       margin:.5rem 0 .9rem; background:var(--paper); border:1px solid var(--rule); border-top:4px solid var(--wine); border-radius:12px;}
.hero h1 {font-size:2.15rem; font-weight:700; line-height:1.25; margin:0; padding:0; color:var(--wine);}
.hero p {margin:.45rem 0 0; color:var(--muted); max-width:36rem; line-height:1.75;}
.motif {display:flex; flex-direction:column; align-items:flex-end; gap:.45rem;}
.motif-row {display:flex; gap:4px; align-items:flex-end;}
.motif i {width:15px; height:36px; border-radius:3px; background:var(--wine); transform-origin:bottom;
          animation:rise .45s cubic-bezier(.2,.8,.2,1) both; animation-delay:var(--d);}
.motif i.gap {background:transparent; border:2px dashed var(--wine-light); animation:rise .45s both, gap 1.4s ease-in-out 1.3s 2;}
.motif span {font-size:.78rem; color:var(--muted);}
@keyframes rise {from {transform:scaleY(.05); opacity:0;} to {transform:scaleY(1); opacity:1;}}
@keyframes gap {50% {border-color:var(--wine); background:var(--wine-soft);}}
.hd-stats {display:grid; grid-template-columns:repeat(4, 1fr); gap:.7rem; margin:0 0 .4rem;}
.hd-stats div {background:var(--paper); border:1px solid var(--rule); border-radius:10px; padding:.65rem 1rem;}
.hd-stats dd {margin:0; font-size:1.55rem; font-weight:700; color:var(--ink); font-variant-numeric:tabular-nums; line-height:1.2;}
.hd-stats dt {font-size:.8rem; color:var(--muted);}
.hd-stats .wait {border-color:var(--wine-light); background:var(--wine-soft);}
.hd-stats .wait dd {color:var(--wine);}
@media (max-width: 760px) {.hero {grid-template-columns:1fr;} .motif {align-items:flex-start;} .hd-stats {grid-template-columns:repeat(2, 1fr);}}

/* cases: the thick edge is on the reading-start side in both languages */
[class*="st-key-case_"] {border-inline-start-width:6px !important; background:var(--paper);}
[class*="st-key-case_documented"] {border-inline-start-color:var(--olive) !important;}
[class*="st-key-case_record"] {border-inline-start-color:var(--ochre) !important;}
[class*="st-key-case_unknown"], [class*="st-key-case_review"] {border-inline-start-color:var(--wine) !important;}
[class*="st-key-case_order"] {border-inline-start-color:var(--ink) !important;}
[class*="st-key-case_drug"] {border-inline-start-color:var(--ochre) !important;}
[class*="st-key-case_explore"] {border-inline-start-color:var(--wine-light) !important;}
.cs-body a {color:var(--wine);}
.cs-top {display:flex; align-items:baseline; gap:.9rem; flex-wrap:wrap;}
.cs-pt {font-size:1.35rem; font-weight:700; color:var(--ink);}
.cs-drug {color:var(--muted);}
.cs-badge {margin-inline-start:auto; font-size:.85rem; font-weight:600; padding:.15rem .7rem; border-radius:99px;}
.b-documented_reason {background:var(--olive-soft); color:var(--olive);}
.b-record_conflict {background:var(--ochre-soft); color:var(--ochre);}
.b-unknown, .b-review {background:var(--wine-soft); color:var(--wine);}

/* 12-month dispensing strip: oldest month at the reading start; hover a month to read it */
.strip {display:flex; gap:3px; margin:.8rem 0 .15rem;}
.strip i {flex:1; height:24px; border-radius:3px; border:1px solid var(--rule); background:var(--paper);
          position:relative; cursor:default; transition:transform .12s ease;}
.strip i:hover {transform:scaleY(1.25); z-index:2;}
.strip i::after {content:attr(data-tip); position:absolute; bottom:135%; left:50%; transform:translateX(-50%);
                 white-space:nowrap; background:var(--ink); color:#fff; font-style:normal; font-size:.75rem;
                 padding:.2rem .5rem; border-radius:4px; opacity:0; pointer-events:none; transition:opacity .12s ease;}
.strip i:hover::after {opacity:1;}
.strip i:nth-child(-n+2)::after {left:auto; right:auto; inset-inline-start:0; transform:none;}
.strip i:nth-last-child(-n+2)::after {left:auto; right:auto; inset-inline-end:0; transform:none;}
.strip i.both {background:var(--wine); border-color:var(--wine);}
.strip i.paper {background:var(--wine-light); border-color:var(--wine-light);}
.strip i.sys {background:var(--ochre-soft); border:2px solid var(--ochre);}
.strip-ax {display:flex; justify-content:space-between; font-size:.75rem; color:var(--muted);}
.kpis {grid-template-columns:repeat(5, 1fr); margin:.2rem 0 1rem;}
@media (max-width: 760px) {.kpis {grid-template-columns:repeat(2, 1fr);}}

/* agent stages */
.stages {display:flex; flex-wrap:wrap; gap:.45rem; margin:.6rem 0 .2rem;}
.stg {display:inline-flex; align-items:center; gap:.45rem; padding:.32rem .8rem; border-radius:99px; font-size:.84rem;
      border:1px solid var(--rule); background:var(--paper); color:var(--muted); transition:background .25s ease, color .25s ease;}
.stg.done {background:var(--wine); border-color:var(--wine); color:#fff;}
.stg.cur {border-color:var(--wine); color:var(--wine); font-weight:600;}
.stg.cur::before {content:""; width:8px; height:8px; border-radius:50%; background:var(--wine); animation:pulse 1s ease-in-out infinite;}
@keyframes pulse {50% {opacity:.25; transform:scale(.7);}}

/* dispensing map: all patients at once */
.map {display:grid; grid-template-columns:1fr 1fr; gap:0 2.2rem; margin:.2rem 0 .6rem;}
.map-row {display:grid; grid-template-columns:3.4rem 1fr 4.2rem; align-items:center; gap:.55rem; padding:2px .3rem; border-radius:4px;}
.map-row:hover {background:var(--wine-soft);}
.map-row.flagged .map-pt {color:var(--wine);}
.map-head .strip-ax {margin:0 0 .15rem;}
.map-pt {font-size:.78rem; font-weight:600; color:var(--muted); direction:ltr; unicode-bidi:isolate; text-align:start;}
.strip.mini {margin:0; gap:2px;}
.strip.mini i {height:13px; border-radius:2px;}
.strip.mini i:hover {transform:scaleY(1.5);}
.map-tag {font-size:.72rem; font-weight:700; color:var(--wine);}
.map-tag.c {color:var(--ochre);}
@media (max-width: 760px) {.map {grid-template-columns:1fr;}}
.cs-gap {margin:.6rem 0 .2rem; font-weight:600; color:var(--muted);}
.cs-gap.over {color:var(--wine);}
.cs-body {display:grid; grid-template-columns:max-content 1fr; gap:.3rem 1rem; margin:.6rem 0 .3rem; line-height:1.7;}
.cs-body dt {color:var(--muted); font-size:.9rem;}
.cs-body dd {margin:0;}
.cs-act {padding-top:.55rem; border-top:1px dashed var(--rule);}
.legend {display:flex; gap:1.3rem; flex-wrap:wrap; font-size:.85rem; color:var(--muted); margin:.2rem 0 .8rem;}
.legend span {display:inline-flex; align-items:center; gap:.4rem;}
.legend i {display:inline-block; width:16px; height:12px; border-radius:2px; border:1px solid var(--rule);}
.panel-note {color:var(--muted); font-size:.9rem; line-height:1.7; min-height:3.2em;}
.rec {border-inline-start:3px solid var(--rule); padding:.15rem .7rem; margin:.35rem 0; line-height:1.7;}
.rec small {color:var(--muted);}
@media (prefers-reduced-motion: reduce) {* {transition:none !important; animation:none !important;}}
</style>"""
st.markdown(CSS.replace("__DIR__", "rtl" if RTL else "ltr").replace("__ALIGN__", "right" if RTL else "left")
            .replace("__UP_BTN__", tx("up_btn")).replace("__UP_LIMIT__", tx("up_limit")), unsafe_allow_html=True)

# ---------- one private database per browser session, demo data loaded on first visit ----------
# The session id also sits in the address (?s=...), so refreshing the page keeps the same session.
if "sid" not in st.session_state:
    prev = str(st.query_params.get("s", ""))
    resumed = bool(re.fullmatch(r"[0-9a-f]{10}", prev)) and os.path.exists(os.path.join(tempfile.gettempdir(), "espada", prev, "session.db"))
    st.session_state.sid = prev if resumed else uuid.uuid4().hex[:10]
    st.session_state.outdir = os.path.join(tempfile.gettempdir(), "espada", st.session_state.sid)
    st.session_state.run_id = None
    st.session_state.loaded = resumed or None
    st.session_state.seen_files = set()
    st.query_params["s"] = st.session_state.sid
con = store.connect(os.path.join(st.session_state.outdir, "session.db"))
if st.session_state.loaded and st.session_state.run_id is None:  # resumed after a refresh: pick up the last run and files
    last = store.rows(con, "SELECT run_id FROM cases ORDER BY created DESC LIMIT 1")
    st.session_state.run_id = last[0]["run_id"] if last else None


def reset_session():
    """Empty this session's database and remove the reports made from the old data."""
    store.reset(con)
    out = st.session_state.outdir
    for f in (os.listdir(out) if os.path.isdir(out) else []):
        if f.endswith((".pdf", ".csv")):
            os.remove(os.path.join(out, f))


def load_demo():
    reset_session()
    st.session_state.seen_files = set()
    for name in sorted(os.listdir(DEMO)):
        path = os.path.join(DEMO, name)
        store.load(con, ingest.ingest(path, name), name)
        st.session_state.seen_files.add(hashlib.sha1(open(path, "rb").read()).hexdigest())


if not st.session_state.loaded:
    load_demo()
    st.session_state.loaded = True

q = lambda s, a=(): store.rows(con, s, a)[0]["n"]
esc = lambda s: html.escape(str(s or ""))  # record text is shown as text, never as markup
ltr = lambda s: f"<bdi dir='ltr'>{esc(s)}</bdi>"  # codes and dates keep their order inside Arabic text
own = lambda s: f"<bdi dir='auto'>{esc(s)}</bdi>"  # record text keeps its own direction (Arabic in English, or the reverse)
own_par = lambda s: f"<div dir='auto' style='text-align:start'>{esc(s)}</div>"  # a whole paragraph aligns to its own language
SEP = tx("list_sep")
QO, QC = ("«", "»") if RTL else ("“", "”")  # quotation marks of the page's language
cls_name = lambda c: tx(f"cls_{c}") if c in ("documented_reason", "record_conflict", "unknown") else "-"
cause_name = lambda c: tx(f"cause_{c}") if c and c != "none" else "-"


def months12():
    ref = pd.Period(st.session_state.get("ref", REVIEW_DATE), "M")
    return [ref - k for k in range(12, 0, -1)]


def cells_html(seen, months, who=""):
    """One square per month: did the patient receive the drug, and on which record?"""
    out = []
    for m in months:
        s = seen.get(str(m), set())
        cls, tip = (("both", "s_both") if {"paper", "system"} <= s else ("sys", "s_sys") if "system" in s
                    else ("paper", "s_paper") if s else ("", "s_none"))
        out.append(f"<i class='{cls}' data-tip='{esc(who + tx('s_in', tip=tx(tip), m=m.strftime('%m/%Y')))}'></i>")
    return "".join(out)


def axis_html(months):
    return f"<div class='strip-ax'><span>{months[0].strftime('%m/%Y')}</span><span>{months[-1].strftime('%m/%Y')}</span></div>"


def strip_html(patient):
    """The 12-month strip of one patient."""
    seen, months = {}, months12()
    for r in store.rows(con, "SELECT substr(date,1,7) m, source FROM dispenses WHERE patient=?", (patient,)):
        seen.setdefault(r["m"], set()).add(r["source"])
    return f"<div class='strip'>{cells_html(seen, months)}</div>" + axis_html(months)


def map_html():
    """Every patient's 12 months at once; rows the calculation flags are tagged (before any investigation)."""
    months, seen = months12(), {}
    for r in store.rows(con, "SELECT patient, substr(date,1,7) m, source FROM dispenses"):
        seen.setdefault(r["patient"], {}).setdefault(r["m"], set()).add(r["source"])
    flags = {g["patient"]: g["kind"] for g in analysis.detect_gaps(con, dt.date.fromisoformat(str(st.session_state.get("ref", REVIEW_DATE))))}
    rows = []
    for p in sorted(seen):
        tag = {"gap": f"<span class='map-tag'>{tx('tag_gap')}</span>",
               "conflict": f"<span class='map-tag c'>{tx('tag_conflict')}</span>"}.get(flags.get(p), "<span></span>")
        rows.append(f"<div class='map-row{' flagged' if p in flags else ''}'><span class='map-pt'>{esc(p)}</span>"
                    f"<div class='strip mini'>{cells_html(seen[p], months, p + ': ')}</div>{tag}</div>")
    head = f"<div class='map-row map-head'><span></span>{axis_html(months)}<span></span></div>"
    half = (len(rows) + 1) // 2
    cols = [rows[:half], rows[half:]]
    n_gap = sum(1 for k in flags.values() if k == "gap")
    return (f"<p class='panel-note'>{tx('map_count', g=n_gap, c=len(flags) - n_gap, n=len(seen))}</p><div class='map'>"
            + "".join(f"<div class='map-col'>{head}{''.join(c)}</div>" for c in cols if c) + "</div>")


STAGES = [("data_overview", "stg_data_overview"), ("check_drug_names", "stg_check_drug_names"), ("detect_gaps", "stg_detect_gaps"),
          ("investigate", "stg_investigate"), ("forecast_quantities", "stg_forecast_quantities"), ("draft_order", "stg_draft_order"),
          ("finish", "stg_finish")]


def stages_html(prog):
    """The stages the agent can take; filled when it chose them, pulsing while it works on one. Unused stages stay plain."""
    chips = "".join(f"<span class='stg{' done' if k in prog['done'] and k != prog['cur'] else ''}{' cur' if k == prog['cur'] else ''}'>{tx(label)}</span>"
                    for k, label in STAGES)
    return (f"<div class='stages'>{chips}</div><p class='panel-note' style='min-height:0'>"
            f"{tx('stg_counts', s=prog['steps'], c=len(prog['cases']))}</p>")


def forecast_chart(fc):
    """One series, so one hue and no legend; the range is a thin rule; numbers on hover."""
    import altair as alt
    df = pd.DataFrame([{"drug": x["drug"], "units": x["forecast_units"], "low": x["low"], "high": x["high"],
                        "active": x["active_patients"]} for x in fc])
    tip = [alt.Tooltip("drug:N", title=tx("o_drug")), alt.Tooltip("units:Q", title=tx("o_units")),
           alt.Tooltip("low:Q", title=tx("o_low")), alt.Tooltip("high:Q", title=tx("o_high")), alt.Tooltip("active:Q", title=tx("o_active"))]
    x = alt.X("drug:N", title=None, sort=None, axis=alt.Axis(labelAngle=0, labelFontSize=12, labelColor="#2E1A1D", labelLimit=0))
    bars = alt.Chart(df).mark_bar(color="#7B1E2E", cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=46).encode(
        x=x, y=alt.Y("units:Q", title=None, axis=alt.Axis(grid=True, gridColor="#E8DCCB", domain=False, ticks=False,
                                                           labelColor="#76615B", tickCount=4)), tooltip=tip)
    rng = alt.Chart(df).mark_rule(color="#2E1A1D", strokeWidth=2).encode(x=x, y="low:Q", y2="high:Q", tooltip=tip)
    caps = alt.Chart(df).mark_tick(color="#2E1A1D", thickness=2, size=16).encode(x=x, y="high:Q", tooltip=tip)
    return ((bars + rng + caps).properties(height=230)
            .configure_view(strokeWidth=0).configure(background="transparent", font="IBM Plex Sans Arabic")
            .configure_axis(labelFont="IBM Plex Sans Arabic"))


LEGEND = (f"<div class='legend'><span><i style='background:var(--wine)'></i>{tx('lg_both')}</span>"
          f"<span><i style='background:var(--wine-light)'></i>{tx('lg_paper')}</span>"
          f"<span><i style='background:var(--ochre-soft);border:2px solid var(--ochre)'></i>{tx('lg_sys')}</span>"
          f"<span><i style='background:var(--paper)'></i>{tx('lg_none')}</span><span>{tx('lg_hover')}</span></div>")


def patient_records(patient):
    """Every note and call for one patient, newest first, shown as plain text in its own direction."""
    recs = store.rows(con, "SELECT rec_id, kind, date, text FROM records WHERE patient=? ORDER BY date DESC", (patient,))
    if not recs:
        return f"<p class='panel-note'>{tx('no_records')}</p>"
    return "".join(f"<div class='rec'>{own_par(r['text']) if r['text'] else '<i>' + tx('empty_record') + '</i>'}<small style='display:block'>"
                   + tx("rec_meta", kind=tx("rec_note" if r["kind"] == "note" else "rec_call"),
                        date=ltr(r["date"] or tx("no_date")), id=ltr(r["rec_id"])) + "</small></div>" for r in recs)


# ---------- header ----------
# The language switch reruns in place (no page load, so no blank flash); the page then lays itself out in the new direction.
top = st.columns([6, 1.3], vertical_alignment="center")
pick = top[1].segmented_control("Language", ["en", "ar"] if RTL else ["ar", "en"], default=L, key=f"lang_pick_{L}", label_visibility="collapsed",
                                format_func={"ar": "العربية", "en": "English"}.get)
if pick and pick != L:
    st.session_state.lang = pick
    st.query_params["lang"] = pick
    st.rerun()
top[0].markdown(f"<div class='brand'><span class='brand-mark'><i></i><i></i><i></i><i class='g'></i></span>{tx('brand')}</div>", unsafe_allow_html=True)

# the motif: twelve months of dispensing that stop, the gap this tool looks for. Static content, so it animates
# once per page (and once per language switch), not on every click.
motif = "".join(f"<i style='--d:{k * 70}ms' class='{'on' if k < 10 else 'gap'}'></i>" for k in range(12))
st.markdown(f"<div class='hero'><div class='hero-text'><h1>{tx('title')}</h1><p>{tx('tagline')}</p></div>"
            f"<div class='motif' aria-hidden='true'><div class='motif-row'>{motif}</div><span>{tx('motif_caption')}</span></div></div>",
            unsafe_allow_html=True)
stats = [("st_patients", q("SELECT COUNT(DISTINCT patient) n FROM dispenses"), ""),
         ("st_dispenses", q("SELECT COUNT(*) n FROM dispenses"), ""),
         ("st_records", q("SELECT COUNT(*) n FROM records"), ""),
         ("st_waiting", q("SELECT COUNT(*) n FROM cases WHERE status IN ('proposed','manual_review')"), "wait")]
st.markdown("<dl class='hd-stats'>" + "".join(f"<div class='{c}'><dd>{n}</dd><dt>{tx(k)}</dt></div>" for k, n, c in stats) + "</dl>",
            unsafe_allow_html=True)
HAS_KEY = bool(llm._cfg("GEMINI_API_KEY"))
if not HAS_KEY:
    st.warning(tx("no_key"))
if st.session_state.get("flash"):
    st.toast(st.session_state.pop("flash"), icon=":material/check_circle:")

tab_data, tab_run, tab_approve, tab_out = st.tabs([tx("tab_data"), tx("tab_run"), tx("tab_approve"), tx("tab_out")])

# ---------- ① data ----------
with tab_data:
    c0, c1, c2 = st.columns([4, 1.4, 1.1], vertical_alignment="center")
    c0.markdown(tx("data_intro"))
    if c1.button(tx("reload_demo"), width="stretch"):
        load_demo(); st.session_state.run_id, st.session_state.summary, st.session_state.last_stages = None, None, None; st.rerun()
    if c2.button(tx("clear_data"), width="stretch"):
        reset_session()
        st.session_state.seen_files, st.session_state.run_id, st.session_state.summary, st.session_state.last_stages = set(), None, None, None
        st.rerun()
    if q("SELECT COUNT(*) n FROM dispenses"):
        st.subheader(tx("map_h"))
        st.caption(tx("map_help"))
        st.markdown(map_html() + LEGEND, unsafe_allow_html=True)
    st.subheader(tx("upload_h"))
    st.caption(tx("upload_help"))
    ups = st.file_uploader(tx("choose_files"), type=["xlsx", "csv"], accept_multiple_files=True)
    for f in ups or []:
        data = f.getvalue()
        try:
            cols = ingest.columns(data, f.name)[0]
        except Exception as e:
            st.error(tx("read_fail", name=f.name, err=e)); continue
        kind, roles = ingest.classify_table(pd.DataFrame(columns=cols))
        with st.expander(f"📄 {f.name}: " + (tx("recognised", kind=tx(KINDS[kind])) if kind else tx("not_recognised")), expanded=not kind):
            mapping = None
            if not kind or st.checkbox(tx("edit_mapping"), key=f"m{f.name}"):
                k = st.selectbox(tx("file_kind"), list(KINDS), format_func=lambda x: tx(KINDS[x]), key=f"k{f.name}")
                opts = ["—"] + cols
                need = {"paper": ["patient", "drug"], "dispense": ["patient", "drug", "date", "qty"], "notes": ["patient", "date", "text"]}[k]
                sel = {r: st.selectbox(tx(f"role_{r}"), opts, index=opts.index(roles[r]) if r in roles else 0, key=f"{r}{f.name}") for r in need}
                mapping = {"kind": k, "roles": {r: (v if v != "—" else None) for r, v in sel.items()}}
            rec_kind = st.radio(tx("text_records"), ["note", "call"], horizontal=True, key=f"t{f.name}",
                                format_func=lambda x: tx("rk_notes" if x == "note" else "rk_calls"),
                                index=1 if ("call" in f.name.lower() or "اتصال" in f.name) else 0)
            digest = hashlib.sha1(data).hexdigest()
            if digest in st.session_state.seen_files:  # the same content twice would double the dispenses and inflate the order
                st.caption(tx("already_read"))
            elif st.button(tx("read_file"), key=f"b{f.name}"):
                try:
                    res = ingest.ingest(data, f.name, kind_hint=rec_kind, mapping=mapping)
                except Exception as e:
                    st.error(tx("mapping_fail", err=e))
                else:
                    store.load(con, res, f.name)
                    st.session_state.seen_files.add(digest)
                    st.session_state.flash = tx("file_loaded", name=f.name, d=len(res["dispenses"]), r=len(res["records"]), i=len(res["issues"]))
                    st.rerun()
    with st.expander(tx("add_one")):
        with st.form("add"):
            kind = st.selectbox(tx("add_kind"), ["note", "call", "dispense"],
                                format_func=lambda x: tx({"note": "ak_note", "call": "ak_call", "dispense": "ak_disp"}[x]))
            pat = st.text_input(tx("role_patient"), "P-002")
            date = st.date_input(tx("role_date"), dt.date.today())
            text = st.text_area(tx("add_text"))
            drug = st.text_input(tx("add_drug"), "Adalimumab 40mg")
            qty = st.number_input(tx("add_qty"), 0.0, 100.0, 2.0)
            if st.form_submit_button(tx("add_btn")):
                p = ingest.norm_patient(pat)
                problem = (tx("need_patient") if not p
                           else tx("need_text") if kind != "dispense" and not text.strip()
                           else tx("need_drug") if kind == "dispense" and (not drug.strip() or qty <= 0) else None)
                if problem:
                    st.error(problem)
                else:
                    if kind == "dispense":
                        store.write(con, "INSERT INTO dispenses VALUES(?,?,?,?,?)", (p, ingest.canonical_drug(drug), date.isoformat(), qty, "system"))
                    else:
                        store.write(con, "INSERT INTO records VALUES(?,?,?,?,?)", (f"{kind[0].upper()}-{uuid.uuid4().hex[:6]}", p, kind, date.isoformat(), text.strip()))
                    st.session_state.flash = tx("added", p=p)
                    st.rerun()
    pats = [r["patient"] for r in store.rows(con, "SELECT DISTINCT patient FROM dispenses ORDER BY patient")]
    if pats:
        st.subheader(tx("browse_h"))
        look = st.selectbox(tx("patient"), pats, index=pats.index("P-002") if "P-002" in pats else 0, key="look")
        info = store.rows(con, "SELECT drug, MAX(date) last FROM dispenses WHERE patient=? GROUP BY drug", (look,))
        status = store.rows(con, "SELECT status FROM patient_status WHERE patient=? ORDER BY at DESC LIMIT 1", (look,))
        with st.container(border=True, key="case_explore"):
            st.markdown(
                f"<div class='cs-top'><span class='cs-pt'>{ltr(look)}</span>"
                f"<span class='cs-drug'>{SEP.join(own(i['drug']) for i in info if i['drug'])}</span>"
                f"<span class='cs-badge b-review'>{tx('last_disp', d=ltr(max(i['last'] for i in info)))}"
                + (f"{SEP}{actions.status_name(status[0]['status'], L)}" if status else "") + "</span></div>"
                + strip_html(look) + LEGEND + patient_records(look), unsafe_allow_html=True)
    issues = [{tx("c_file"): r["file"], tx("c_row"): r["row"], tx("c_problem"): issue_text(r["problem"], L)}
              for r in store.rows(con, "SELECT file, row, problem FROM issues")]
    if issues:
        with st.expander(tx("issues_x", n=len(issues))):
            st.dataframe(pd.DataFrame(issues), width="stretch", hide_index=True)

# ---------- ② run ----------
with tab_run:
    st.subheader(tx("goal_h"))
    preset = st.radio(tx("goal"), list(GOALS) + ["g_own"], horizontal=True, label_visibility="collapsed", format_func=tx, key="preset")
    goal = st.text_area(tx("goal_text"), tx(GOALS[preset]) if preset in GOALS else "", height=80)
    c1, c2, c3 = st.columns([1, 1, 1], vertical_alignment="bottom")
    ref = c1.date_input(tx("ref_date"), REVIEW_DATE, help=tx("ref_help"))
    st.session_state.threshold = c2.selectbox(tx("threshold"), list(range(1, 13)), index=2, format_func=str)  # "3", never "٣", in both languages
    if c3.button(tx("run_btn"), type="primary", disabled=not goal.strip() or not HAS_KEY, width="stretch",
                 help=None if HAS_KEY else tx("need_key")):
        if q("SELECT COUNT(*) n FROM dispenses") == 0:
            st.error(tx("no_data"))
        else:
            tracker = st.empty()
            prog = {"done": [], "cur": None, "steps": 0, "cases": set()}  # nothing is marked until the agent chooses it
            tracker.markdown(stages_html(prog), unsafe_allow_html=True)
            box = st.status(tx("working"), expanded=True)
            def show(step, who, tool, args, result):
                tag = tx("planner") if who == "planner" else tx("investigator", p=who)
                box.write(f"**{step}. {tag} {'←' if RTL else '→'} {tool}** `{json.dumps(args, ensure_ascii=False)[:120]}`")
                stage = "investigate" if who != "planner" or tool == "investigate_cases" else tool
                if who != "planner":
                    prog["cases"].add(who)
                if stage in dict(STAGES) and stage not in prog["done"]:
                    prog["done"].append(stage)
                prog["cur"], prog["steps"] = (None if stage == "finish" else stage), step
                tracker.markdown(stages_html(prog), unsafe_allow_html=True)
            run = agent.Run(con, ref, on_step=show, threshold=st.session_state.threshold, lang=L)
            st.session_state.run_id, st.session_state.ref = run.id, ref
            summary = run.plan(goal)
            box.update(label=tx("finished"), state="complete")
            st.session_state.summary, st.session_state.stopped = summary, run.stopped
            st.session_state.last_stages = {**prog, "cur": None}
            st.rerun()
    if st.session_state.get("last_stages"):
        st.caption(tx("stg_last"))
        st.markdown(stages_html(st.session_state.last_stages), unsafe_allow_html=True)
    if st.session_state.get("summary"):
        if st.session_state.get("stopped"):
            st.warning(st.session_state.summary + "\n\n" + tx("stopped_hint"))
        else:
            st.success(st.session_state.summary + "\n\n" + tx("see_approvals"))
    if st.session_state.run_id:
        tr = store.rows(con, f'SELECT step AS "{tx("c_step")}", tool AS "{tx("c_tool")}", args AS "{tx("c_input")}", '
                             f'substr(result,1,300) AS "{tx("c_result")}" FROM trace WHERE run_id=? ORDER BY step', (st.session_state.run_id,))
        with st.expander(tx("trace_x", n=len(tr))):
            st.dataframe(pd.DataFrame(tr), width="stretch", hide_index=True)

# ---------- ③ approvals ----------
with tab_approve:
    st.subheader(tx("approve_h"))
    st.caption(tx("approve_help"))
    pending = store.rows(con, "SELECT * FROM cases WHERE status IN ('proposed','manual_review')")
    thr = st.session_state.get("threshold", 3)
    def months_off(c):
        d = json.loads(c["detail"] or "{}")
        return d.get("months_since_last", 0) if isinstance(d, dict) else -1
    pending.sort(key=lambda c: (c["kind"] == "order", c["kind"] == "drug_name", -months_off(c)))  # priority: longest gap first
    decided = q("SELECT COUNT(*) n FROM cases WHERE status IN ('approved','rejected','done','failed')")
    if pending or decided:
        st.progress(decided / (decided + len(pending)), text=tx("progress", d=decided, n=decided + len(pending)))
    if not pending:
        st.info(tx("no_pending"))
    else:
        groups = {"f_all": lambda c: True,
                  "f_over": lambda c: c["kind"] != "order" and months_off(c) >= thr,
                  "f_unknown": lambda c: c["kind"] != "order" and (c["classification"] == "unknown" or c["status"] == "manual_review"),
                  "f_conflict": lambda c: c["classification"] == "record_conflict",
                  "f_doc": lambda c: c["kind"] != "order" and c["classification"] == "documented_reason" and c["status"] == "proposed",
                  "f_drug": lambda c: c["kind"] == "drug_name",
                  "f_order": lambda c: c["kind"] == "order"}
        counts = {g: sum(map(f, pending)) for g, f in groups.items()}
        shown = [g for g in groups if counts[g]]
        pick = st.segmented_control(tx("show"), shown[::-1] if RTL else shown, format_func=lambda g: f"{tx(g)} ({counts[g]})",
                                    default="f_all", key="filter", label_visibility="collapsed") or "f_all"
        pending = [c for c in pending if groups[pick](c)]
        if any(c["kind"] not in ("order", "drug_name") for c in pending):
            st.markdown(LEGEND, unsafe_allow_html=True)
    for c in pending:
        if c["kind"] == "drug_name":
            d = json.loads(c["detail"])
            box = st.container(border=True, key=f"case_drug_{c['case_id']}")
            box.markdown(
                f"<div class='cs-top'><span class='cs-pt'>{own(d['name'])}</span><span class='cs-drug'>{'←' if RTL else '→'} {own(d['canonical'])}</span>"
                f"<span class='cs-badge b-record_conflict'>{tx('drug_badge')}</span></div><dl class='cs-body'>"
                f"<dt>{tx('ext_source')}</dt><dd>{tx('rxnav_line', m=own(d['matched']), i=SEP.join(map(own, d['ingredients'])))} "
                f"(<a href='{esc(d['link'])}' target='_blank'>RxCUI {ltr(d['rxcui'])}</a>)</dd>"
                f"<dt>{tx('affected')}</dt><dd>{tx('affected_n', n=d['rows'], p=SEP.join(map(ltr, d['patients'])))}</dd>"
                f"<dt>{tx('explanation')}</dt><dd>{tx('drug_reason', name=own(d['name']), ing=own(d['ingredients'][0]), canon=own(d['canonical']), n=d['rows'])}</dd></dl>"
                f"<div class='cs-act'>{tx('proposed_action')} <b>{tx('unify_to', c=own(d['canonical']))}</b>. {tx('unify_first')}</div>",
                unsafe_allow_html=True)
        elif c["kind"] == "order":
            box = st.container(border=True, key=f"case_order_{c['case_id']}")
            box.markdown(f"<div class='cs-top'><span class='cs-pt'>{tx('order_h')}</span>"
                         f"<span class='cs-badge b-documented_reason'>{tx('draft')}</span></div>"
                         f"<p class='panel-note'>{tx('order_note')}</p>", unsafe_allow_html=True)
            # show what approval will actually send: the forecast as of now, after any approvals so far
            live = analysis.forecast(con, dt.date.fromisoformat(c["drug"])) if len(c["drug"] or "") == 10 else []
            od = pd.DataFrame(live or json.loads(c["detail"]))
            od["excluded_patients"] = od["excluded_patients"].map(lambda v: ", ".join(v) if v else tx("nobody"))
            box.dataframe(od[["drug", "forecast_units", "low", "high", "active_patients", "excluded_patients"]]
                          .rename(columns={"drug": tx("o_drug"), "forecast_units": tx("o_units"), "low": tx("o_low"), "high": tx("o_high"),
                                           "active_patients": tx("o_active"), "excluded_patients": tx("o_excl")}),
                          hide_index=True, width="stretch")
        else:
            review = c["status"] != "proposed"
            cls = "review" if review else c["classification"]
            box = st.container(border=True, key=f"case_{cls}_{c['case_id']}")
            rec = store.rows(con, "SELECT kind, date, text FROM records WHERE rec_id=?", (c["evidence_id"],)) if c["evidence_id"] else []
            ev = (f"<b>{QO}{own(c['quote'])}{QC}</b><br><small>" + tx("rec_meta", kind=tx("rec_note" if rec[0]["kind"] == "note" else "rec_call"),
                                                                 date=ltr(rec[0]["date"]), id=ltr(c["evidence_id"])) + "</small>" if rec
                  else tx("conflict_ev") if c["classification"] == "record_conflict" else tx("no_cause_rec"))
            mo = months_off(c)
            gap = (f"<div class='cs-gap over'>{tx('gap_over', m=mo, t=thr)}</div>" if mo >= thr
                   else f"<div class='cs-gap'>{tx('gap', m=mo)}</div>" if mo > 0 else "")
            badge = tx("needs_review") if review else cls_name(c["classification"])
            cause = cause_name(c["cause"])
            if review:  # a clear sentence first; the technical detail underneath, only when it is in the page's language
                detail = issue_text(c["reason"] or "", L)
                shown = detail and (RTL or not re.search(r"[؀-ۿ]", detail))
                reason = tx("review_reason") + (f"<small style='display:block;color:var(--muted)'>{own(detail)}</small>" if shown else "")
            else:
                reason = own_par(c["reason"] or "-")
            rows = [(tx("nearest") if c["classification"] == "unknown" and rec else tx("evidence"), ev), (tx("explanation"), reason)]
            if c["classification"] == "unknown":
                rows += [(tx("unknown_part"), tx("unknown_text")), (tx("reminder_text"), f"{QO}{tx('reminder')}{QC}")]
            box.markdown(
                f"<div class='cs-top'><span class='cs-pt'>{ltr(c['patient'])}</span><span class='cs-drug'>{own(c['drug'])}</span>"
                f"<span class='cs-badge b-{cls}'>{badge}{SEP + cause if cause != '-' else ''}</span></div>"
                + strip_html(c["patient"]) + gap
                + "<dl class='cs-body'>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"
                + f"<div class='cs-act'>{tx('proposed_action')} <b>{actions.label(c['action'], L)}</b></div>",
                unsafe_allow_html=True)
        cols = box.columns([2.2, 1, 1, 1.4], vertical_alignment="center")
        choices = ([c["action"]] + sorted((agent.ALLOWED.get(c["classification"], set()) | {"pharmacist_call"}) - {c["action"]})
                   if c["kind"] not in ("order", "drug_name") else [c["action"]])
        new = cols[0].selectbox(tx("action"), choices, format_func=lambda a: actions.label(a, L), key=f"s{c['case_id']}", label_visibility="collapsed")
        if cols[1].button(tx("approve"), key=f"a{c['case_id']}", type="primary", width="stretch"):
            st.session_state.flash = actions.decide(con, c["case_id"], "approve", new_action=new, lang=L)["result"]; st.rerun()
        if cols[2].button(tx("reject"), key=f"r{c['case_id']}", width="stretch"):
            st.session_state.flash = actions.decide(con, c["case_id"], "reject", lang=L)["result"]; st.rerun()
        if c["kind"] not in ("order", "drug_name"):
            with cols[3].popover(tx("all_records"), width="stretch"):
                st.markdown(f"**{ltr(c['patient'])}**" + strip_html(c["patient"]) + patient_records(c["patient"]), unsafe_allow_html=True)

    calls = store.rows(con, "SELECT patient FROM cases WHERE status='done' AND action IN ('pharmacist_call','send_reminder') ORDER BY patient")
    if calls:
        st.subheader(tx("call_h"))
        with st.form("callres"):
            who = st.selectbox(tx("patient"), sorted({c["patient"] for c in calls}))
            res = st.text_area(tx("call_q"), tx("call_default"))
            if st.form_submit_button(tx("call_btn"), disabled=not HAS_KEY):
                if not res.strip():
                    st.error(tx("call_need")); st.stop()
                store.write(con, "INSERT INTO records VALUES(?,?,?,?,?)", (f"C-{uuid.uuid4().hex[:6]}", who, "call", dt.date.today().isoformat(), res.strip()))
                run = agent.Run(con, st.session_state.get("ref", REVIEW_DATE), threshold=st.session_state.get("threshold", 3), lang=L)
                st.session_state.run_id = run.id
                gaps = {g["patient"]: g for g in analysis.detect_gaps(con, run.ref)}
                with st.spinner(tx("reinvestigating", p=who)):
                    if who in gaps:
                        out = run.investigate(gaps[who])
                        found = cls_name(out["classification"]) if out["status"] == "proposed" else tx("needs_review")
                        st.session_state.flash = tx("reinvestigated", c=found)
                    else:
                        st.session_state.flash = tx("no_longer_gap")
                st.rerun()

# ---------- ④ results ----------
with tab_out:
    st.subheader(tx("out_h"))
    rid = st.session_state.run_id
    fixed = sum(int(m) for m in re.findall(r"\d+", " ".join(r["result"] for r in store.rows(con, "SELECT result FROM actions WHERE type='correct_record'"))))
    kpis = [("k_reviewed", q("SELECT COUNT(*) n FROM decisions")), ("k_actions", q("SELECT COUNT(*) n FROM actions WHERE case_id IS NOT NULL")),
            ("k_calls", q("SELECT COUNT(*) n FROM actions WHERE type='pharmacist_call'")), ("k_status", q("SELECT COUNT(*) n FROM patient_status")),
            ("k_fixed", fixed)]
    st.markdown("<dl class='hd-stats kpis'>" + "".join(f"<div><dd>{n}</dd><dt>{tx(k)}</dt></div>" for k, n in kpis) + "</dl>",
                unsafe_allow_html=True)
    fc = analysis.forecast(con, dt.date.fromisoformat(str(st.session_state.get("ref", REVIEW_DATE))))
    if fc:
        st.markdown(f"**{tx('fc_h')}**")
        st.caption(tx("fc_help"))
        st.altair_chart(forecast_chart(fc), width="stretch")
    c1, c2 = st.columns(2)
    p1 = c1.container(border=True)
    p1.markdown(f"**{tx('report_h')}**")
    p1.markdown(f"<p class='panel-note'>{tx('report_note')}</p>", unsafe_allow_html=True)
    if p1.button(tx("report_btn"), disabled=not rid, width="stretch", help=None if rid else tx("run_first")):
        files = actions.build_outputs(con, rid, st.session_state.outdir, lang=L)
        actions.send_report(con, rid, files, lang=L)
    # read back from the database, so a click cut short by another click never loses the result
    mail = store.rows(con, "SELECT result FROM actions WHERE type='email' ORDER BY at DESC LIMIT 1")
    if mail:
        p1.caption(mail[0]["result"])
    p2 = c2.container(border=True)
    p2.markdown(f"**{tx('adh_h')}**")
    pats = [r["patient"] for r in store.rows(con, "SELECT DISTINCT patient FROM dispenses ORDER BY patient")]
    if pats:
        who = p2.selectbox(tx("patient"), pats, index=pats.index("P-001") if "P-001" in pats else 0)
        if p2.button(tx("adh_btn"), width="stretch"):
            actions.adherence_report(con, who, st.session_state.outdir, lang=L)
    # the files on disk are the truth: every report this session created, newest first
    out = st.session_state.outdir
    files = sorted((os.path.join(out, f) for f in os.listdir(out) if f.endswith((".pdf", ".csv"))) if os.path.isdir(out) else [],
                   key=os.path.getmtime, reverse=True)
    if files:
        st.markdown(f"**{tx('downloads')}**")
        dl = st.columns(min(len(files), 4))
        for i, p in enumerate(files):
            dl[i % len(dl)].download_button(os.path.basename(p), open(p, "rb").read(), file_name=os.path.basename(p), key=p,
                                            icon=":material/download:", width="stretch")

    def table(title, rows, empty):
        st.markdown(f"**{title}**")
        if rows:
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        else:
            st.caption(empty)
    table(tx("t_actions"), store.rows(con, f'SELECT at AS "{tx("c_time")}", type AS "{tx("c_type")}", detail AS "{tx("c_action")}", '
                                           f'result AS "{tx("c_result")}" FROM actions ORDER BY at DESC'), tx("t_actions_empty"))
    table(tx("t_status"), [{tx("patient"): r["patient"], tx("c_status"): actions.status_name(r["status"], L), tx("c_note"): r["note"], tx("c_time"): r["at"]}
                           for r in store.rows(con, "SELECT * FROM patient_status")], tx("t_status_empty"))
    table(tx("t_decisions"), [{tx("c_time"): r["at"], tx("patient"): r["patient"], tx("c_decision"): tx(f"dec_{r['decision']}"), tx("c_comment"): r["comment"]}
                              for r in store.rows(con, "SELECT d.at, c.patient, d.decision, d.comment FROM decisions d JOIN cases c USING(case_id) ORDER BY d.at DESC")],
          tx("t_decisions_empty"))
    with st.expander(tx("nhs_h")):
        st.write(tx("nhs_text"))
        if os.path.exists(NHS):
            st.line_chart(pd.read_csv(NHS).pivot(index="year_month", columns="product", values="total_quantity"))
            st.caption(tx("nhs_src"))
