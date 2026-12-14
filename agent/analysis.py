"""Deterministic calculations the agent calls as tools: gaps, record comparison, forecast.

Role: member 2 (data and forecast). The language model never does arithmetic.
"""
import datetime as dt, statistics
from collections import defaultdict
from . import store

INACTIVE = {"transferred", "deceased", "paused"}  # must match STATUS_FOR_CAUSE in actions.py


def months_between(a, b):
    return (b.year - a.year) * 12 + b.month - a.month


def _series(con):
    by = defaultdict(list)
    for r in store.rows(con, "SELECT patient, drug, date, qty, source FROM dispenses WHERE drug IS NOT NULL"):
        by[(r["patient"], r["drug"])].append(r)
    return by


def detect_gaps(con, ref_date):
    """Gap: months since the last dispense exceed the patient's usual interval (a due dose was missed).
    Conflict: a month dispensed in the system but blank on the paper sheet (within 3 months)."""
    out = []
    status = {r["patient"]: r["status"] for r in store.rows(con, "SELECT patient, status FROM patient_status")}
    for (pat, drug), recs in sorted(_series(con).items()):
        dates = sorted({dt.date.fromisoformat(r["date"]) for r in recs})
        months = sorted({(d.year, d.month) for d in dates})
        steps = [months_between(dt.date(*a, 1), dt.date(*b, 1)) for a, b in zip(months, months[1:])]
        interval = max(1, round(statistics.median(steps))) if steps else 1
        last = dates[-1]
        since = months_between(last, ref_date)
        sys_m = {(dt.date.fromisoformat(r["date"]).year, dt.date.fromisoformat(r["date"]).month) for r in recs if r["source"] == "system"}
        pap_m = {(dt.date.fromisoformat(r["date"]).year, dt.date.fromisoformat(r["date"]).month) for r in recs if r["source"] == "paper"}
        recent = {m for m in sys_m if 0 < months_between(dt.date(*m, 1), ref_date) <= 3}
        missing_on_paper = sorted(recent - pap_m) if pap_m else []
        if status.get(pat) in INACTIVE:
            continue
        if since > interval:
            out.append({"patient": pat, "drug": drug, "kind": "gap", "last_dispense": last.isoformat(),
                        "usual_interval_months": interval, "months_since_last": since})
        elif missing_on_paper:
            out.append({"patient": pat, "drug": drug, "kind": "conflict", "last_dispense": last.isoformat(),
                        "months_in_system_blank_on_paper": [f"{y}-{m:02d}" for y, m in missing_on_paper]})
    return out


def compare_records(con, patient, ref_date):
    recs = store.rows(con, "SELECT date, source FROM dispenses WHERE patient=?", (patient,))
    ym = lambda r: dt.date.fromisoformat(r["date"]).strftime("%Y-%m")
    sys_m = {ym(r) for r in recs if r["source"] == "system"}
    pap_m = {ym(r) for r in recs if r["source"] == "paper"}
    window = {(ref_date.replace(day=1) - dt.timedelta(days=28 * k)).strftime("%Y-%m") for k in range(1, 4)}
    miss = sorted((sys_m - pap_m) & window) if pap_m else []
    return {"patient": patient, "conflict": bool(miss), "months_in_system_but_blank_on_paper": miss,
            "last_system": max(sys_m) if sys_m else None, "last_paper": max(pap_m) if pap_m else None}


def forecast(con, ref_date):
    """Next-month quantity per drug: 6-month average of monthly totals, scaled to active patients.
    tools/backtest_nhs.py measures a close variant on NHS open data; see its output for the error figures."""
    status = {r["patient"]: r["status"] for r in store.rows(con, "SELECT patient, status FROM patient_status")}
    totals, patients = defaultdict(lambda: defaultdict(float)), defaultdict(set)
    for r in store.rows(con, "SELECT patient, drug, date, qty FROM dispenses WHERE source='system' AND drug IS NOT NULL"):
        d = dt.date.fromisoformat(r["date"])
        if months_between(d, ref_date) <= 0:
            continue
        totals[r["drug"]][(d.year, d.month)] += r["qty"] or 0
        patients[r["drug"]].add(r["patient"])
    out = []
    for drug, by_month in totals.items():
        last6 = [by_month.get(((ref_date.replace(day=1) - dt.timedelta(days=28 * k)).year,
                               (ref_date.replace(day=1) - dt.timedelta(days=28 * k)).month), 0.0) for k in range(1, 7)]
        base = sum(last6) / 6
        allp = patients[drug]
        active = [p for p in allp if status.get(p) not in INACTIVE]
        scale = len(active) / len(allp) if allp else 1
        point = base * scale
        out.append({"drug": drug, "forecast_units": round(point), "low": round(point * 0.82), "high": round(point * 1.18),
                    "active_patients": len(active), "excluded_patients": sorted(set(allp) - set(active)),
                    "basis": "average of the last 6 months, scaled to active patients; range +/-18%"})
    return out
