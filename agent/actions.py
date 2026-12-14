"""Executes ONLY what the pharmacist approved: status updates, record corrections, reminders,
call list, order file, PDF reports and email. Role: member 3 (actions and integration).
"""
import csv, datetime as dt, json, os, re, smtplib, ssl
from email.message import EmailMessage
from email.utils import make_msgid
from . import analysis, store
from .agent import ALLOWED
from .i18n import t
from .llm import _cfg

FONT = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "NotoNaskhArabic.ttf")
STATUS_FOR_CAUSE = {"transferred": "transferred", "deceased": "deceased", "doctor_decision": "paused",
                    "pregnancy": "paused", "travel": "paused", "supply_delay": "active", "other": "active"}
ACTIONS = ["no_reminder", "correct_record", "pharmacist_call", "send_reminder", "send_order", "unify_drug_name"]
label = lambda act, lang="ar": t(f"act_{act}", lang) if act in ACTIONS else act
status_name = lambda s, lang="ar": t(f"status_{s}", lang) if s in ("transferred", "deceased", "paused", "active") else s
STATUS_AR = {s: status_name(s) for s in ("transferred", "deceased", "paused", "active")}
LABEL = {a: label(a) for a in ACTIONS}
REMINDER = t("reminder")  # fixed administrative text, never written by the model
MAX_EMAILS = 5  # per session, so a public demo link cannot be used to send mail in bulk


class NotApproved(Exception):
    pass


def decide(con, case_id, decision, comment="", new_action=None, lang="ar"):
    """decision: approve | reject. The pharmacist may edit the action before approving.
    Rejecting records the decision and changes nothing else."""
    assert decision in ("approve", "reject")
    with store.LOCK:  # a double click or a second browser tab must not run the same action twice
        c = store.rows(con, "SELECT * FROM cases WHERE case_id=?", (case_id,))[0]
        if c["status"] not in ("proposed", "manual_review"):
            return {"case_id": case_id, "result": t("r_already", lang)}
        if decision == "approve" and new_action and new_action != c["action"]:
            allowed = ALLOWED.get(c["classification"], set()) | ({"pharmacist_call"} if c["kind"] != "order" else set())
            if new_action not in allowed:
                raise ValueError("إجراء غير مسموح لهذا التصنيف")
            store.write(con, "UPDATE cases SET action=? WHERE case_id=?", (new_action, case_id))
            comment = f"{t('r_edited', lang, a=label(c['action'], lang), b=label(new_action, lang))} {comment}".strip()
        store.write(con, "INSERT INTO decisions VALUES(?,?,?,?)", (case_id, decision, comment, store.now()))
        store.write(con, "UPDATE cases SET status=? WHERE case_id=?", ("approved" if decision == "approve" else "rejected", case_id))
        return execute(con, case_id, lang) if decision == "approve" else {"case_id": case_id, "result": t("r_rejected", lang)}


def _approved(con, case_id):
    d = store.rows(con, "SELECT decision FROM decisions WHERE case_id=? ORDER BY at DESC LIMIT 1", (case_id,))
    return bool(d) and d[0]["decision"] == "approve"


def execute(con, case_id, lang="ar"):
    if not _approved(con, case_id):  # the hard gate: no recorded approval, no execution
        raise NotApproved(case_id)
    c = store.rows(con, "SELECT * FROM cases WHERE case_id=?", (case_id,))[0]
    detail = json.loads(c["detail"] or "{}")
    act, result = c["action"], ""
    if act == "no_reminder":
        st = STATUS_FOR_CAUSE.get(c["cause"], "active")
        store.write(con, "INSERT OR REPLACE INTO patient_status VALUES(?,?,?,?)", (c["patient"], st, c["quote"] or "", store.now()))
        result = t("r_status", lang, s=status_name(st, lang))
    elif act == "correct_record":
        months = detail.get("months_in_system_blank_on_paper") or []
        sysrows = store.rows(con, "SELECT drug, date FROM dispenses WHERE patient=? AND source='system'", (c["patient"],))
        added = 0
        for r in sysrows:
            if r["date"][:7] in months:
                store.write(con, "INSERT INTO dispenses VALUES(?,?,?,?,?)", (c["patient"], r["drug"], r["date"], None, "paper"))
                added += 1
        result = t("r_corrected", lang, n=added)
    elif act == "pharmacist_call":
        result = t("r_call", lang)
    elif act == "send_reminder":
        result = send_mail(con, t("mail_reminder_subj", lang, p=c["patient"]),
                           t("mail_reminder_body", lang, p=c["patient"], r=t("reminder", lang)), lang=lang)
    elif act == "unify_drug_name":
        before = store.rows(con, "SELECT COUNT(*) n FROM dispenses WHERE drug=?", (c["drug"],))[0]["n"]
        store.write(con, "UPDATE dispenses SET drug=? WHERE drug=?", (detail["canonical"], c["drug"]))
        result = t("r_unified", lang, n=before, a=c["drug"], b=detail["canonical"], id=detail["rxcui"])
    elif act == "send_order":
        # recompute now, so patients approved as transferred, deceased or paused are excluded
        ref = dt.date.fromisoformat(c["drug"]) if len(c["drug"] or "") == 10 else dt.date.today()
        fresh = analysis.forecast(con, ref)
        store.write(con, "UPDATE cases SET detail=? WHERE case_id=?", (json.dumps(fresh, ensure_ascii=False), case_id))
        result = t("r_order", lang)
    store.write(con, "INSERT INTO actions VALUES(?,?,?,?,?)", (case_id, act, label(act, lang), result, store.now()))
    store.write(con, "UPDATE cases SET status='done' WHERE case_id=?", (case_id,))
    return {"case_id": case_id, "result": result}


def _pdf(lang="ar"):
    from fpdf import FPDF
    pdf = FPDF(); pdf.add_page()
    pdf.add_font("naskh", "", FONT); pdf.set_font("naskh", size=12); pdf.set_text_shaping(True)
    w = pdf.w - pdf.l_margin - pdf.r_margin
    base = "L" if lang == "en" else "R"

    def line(s, h=8, size=12, tail=""):
        """One paragraph. tail is record text kept as written: if its script differs from the report's,
        it gets its own line in its own direction, so Arabic and English never share one line."""
        pdf.set_font_size(size)
        other = tail and (bool(_ARABIC.search(tail)) != (lang == "ar"))
        pdf.multi_cell(w, h, _pdf_dates(s if other else s + tail), align=base, new_x="LMARGIN", new_y="NEXT")
        if other:
            pdf.multi_cell(w, h, tail, align="R" if _ARABIC.search(tail) else "L", new_x="LMARGIN", new_y="NEXT")
    return pdf, line


_ARABIC = re.compile(r"[؀-ۿ]")


def _pdf_dates(t):
    """In right-to-left PDF lines a hyphenated 2026-11-05 is drawn reversed; slashes keep their order.
    So dates are printed day/month/year (05/11/2026) and months as month/year (11/2026)."""
    t = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", r"\3/\2/\1", t)
    return re.sub(r"\b(\d{4})-(\d{2})\b", r"\2/\1", t)


def build_outputs(con, run_id, outdir, lang="ar"):
    """Writes the order CSV and the follow-up PDF for approved items of a run. Returns file paths."""
    os.makedirs(outdir, exist_ok=True)
    done = store.rows(con, "SELECT c.*, a.result FROM cases c JOIN actions a USING(case_id) WHERE c.run_id=? ORDER BY c.patient", (run_id,))
    files = []
    order = [c for c in done if c["action"] == "send_order"]
    if order:
        path = os.path.join(outdir, f"order_{run_id}.csv")
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f); w.writerow(t("csv_head", lang))
            for x in json.loads(order[0]["detail"]):
                w.writerow([x["drug"], x["forecast_units"], x["low"], x["high"]])
        files.append(path)
    pdf, line = _pdf(lang)
    sep = t("list_sep", lang)
    line(t("pdf_title", lang), 10, 16)
    line(t("pdf_meta", lang, id=run_id, d=dt.date.today().isoformat()), 7, 9)
    calls = [c for c in done if c["action"] == "pharmacist_call"]
    line(t("pdf_calls", lang, n=len(calls)), 9, 13)
    for c in calls:
        line(t("pdf_call_line", lang, p=c["patient"], d=c["drug"], r=""), 7, 10, tail=c["reason"] or "")
    line(t("pdf_done", lang), 9, 13)
    for c in done:
        if c["action"] != "pharmacist_call":
            who = (t("pdf_order_who", lang) if c["action"] == "send_order" else t("pdf_drug_who", lang, d=c["drug"]) if c["kind"] == "drug_name"
                   else t("pdf_patient_who", lang, p=c["patient"]))
            line(f"• {who}: {label(c['action'], lang)}{sep}{c['result']}", 7, 10)
    if order:
        line(t("pdf_order", lang), 9, 13)
        for x in json.loads(order[0]["detail"]):
            line(t("pdf_order_line", lang, u=x["forecast_units"], d=x["drug"], lo=x["low"], hi=x["high"]), 7, 10)
    pdf_path = os.path.join(outdir, f"report_{run_id}.pdf")
    pdf.output(pdf_path)
    files.append(pdf_path)
    store.write(con, "INSERT INTO actions VALUES(?,?,?,?,?)", (None, "report", t("log_report", lang), ", ".join(map(os.path.basename, files)), store.now()))
    return files


def adherence_report(con, patient, outdir, lang="ar"):
    """One patient's 12-month dispensing history for the specialised committee (the Karak use case)."""
    os.makedirs(outdir, exist_ok=True)
    rows = store.rows(con, "SELECT drug, date, source FROM dispenses WHERE patient=? ORDER BY date", (patient,))
    recs = store.rows(con, "SELECT kind, date, text FROM records WHERE patient=? AND text<>'' ORDER BY date", (patient,))
    st = store.rows(con, "SELECT status, note FROM patient_status WHERE patient=?", (patient,))
    pdf, line = _pdf(lang)
    line(t("adh_title", lang, p=patient), 10, 16)
    line(t("adh_meta", lang, d=dt.date.today().isoformat()), 7, 9)
    by_month = {}
    for r in rows:
        by_month.setdefault(r["date"][:7], set()).add(r["source"])
    months = sorted(by_month)
    line(t("adh_months", lang, n=len(months)), 8, 12)
    for m in months:
        src = t("src_both", lang) if len(by_month[m]) == 2 else (t("src_sys", lang) if "system" in by_month[m] else t("src_paper", lang))
        line(t("adh_month_line", lang, m=m, s=src), 7, 10)
    if rows:
        gaps = [f"{a}→{b}" for a, b in zip(months, months[1:])
                if (int(b[:4]) - int(a[:4])) * 12 + int(b[5:]) - int(a[5:]) > 2]
        line(t("adh_gaps", lang, g=t("list_sep", lang).join(gaps) if gaps else t("none_found", lang)), 8, 11)
    if recs:
        line(t("adh_records", lang), 9, 13)
        for r in recs:
            line(t("adh_rec_line", lang, d=r["date"], k=t("rec_call" if r["kind"] == "call" else "rec_note", lang), t=""), 7, 10, tail=r["text"])
    if st:
        line(t("adh_status", lang, s=status_name(st[0]["status"], lang)), 8, 11)
    path = os.path.join(outdir, f"adherence_{patient}.pdf")
    pdf.output(path)
    store.write(con, "INSERT INTO actions VALUES(?,?,?,?,?)", (None, "adherence_report", t("log_adherence", lang, p=patient), os.path.basename(path), store.now()))
    return path


def send_mail(con, subject, body, files=(), lang="ar"):
    """Sends to the configured team inbox only (MAIL_TO). Records the result either way."""
    host, user, pw, to = _cfg("SMTP_HOST"), _cfg("SMTP_USER"), _cfg("SMTP_PASSWORD"), _cfg("MAIL_TO")
    # counted in both languages, so switching the language cannot reset the per-session cap
    sent = store.rows(con, "SELECT COUNT(*) n FROM actions WHERE type='email' AND (result LIKE 'أُرسل%' OR result LIKE 'Sent%')")[0]["n"]
    if not (host and user and pw and to):
        result = t("mail_not_set", lang)
    elif sent >= MAX_EMAILS:
        result = t("mail_cap", lang, n=MAX_EMAILS)
    else:
        m = EmailMessage()
        m["Subject"], m["From"], m["To"] = subject, user, to
        m["Message-ID"] = make_msgid(domain="espada-agent")
        m.set_content(body)
        for p in files:
            with open(p, "rb") as f:
                kind = ("application", "pdf") if p.endswith(".pdf") else ("text", "csv")
                m.add_attachment(f.read(), maintype=kind[0], subtype=kind[1], filename=os.path.basename(p))
        try:
            port = int(_cfg("SMTP_PORT", "465"))
            ctx = ssl.create_default_context()
            s = smtplib.SMTP_SSL(host, port, timeout=30, context=ctx) if port == 465 else smtplib.SMTP(host, port, timeout=30)
            with s:
                if port != 465:
                    s.starttls(context=ctx)
                s.login(user, pw)
                s.send_message(m)
            result = t("mail_sent", lang, id=m["Message-ID"])
        except Exception as e:
            result = t("mail_failed", lang, e=type(e).__name__)
    store.write(con, "INSERT INTO actions VALUES(?,?,?,?,?)", (None, "email", subject, result, store.now()))
    return result


def send_report(con, run_id, files, lang="ar"):
    return send_mail(con, t("mail_report_subj", lang, id=run_id), t("mail_report_body", lang), files, lang=lang)
