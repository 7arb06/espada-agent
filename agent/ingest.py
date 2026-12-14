"""Reads messy pharmacy files (Excel or CSV) into clean rows.

Role: member 2 (data). Every problem found is reported, never silently guessed.
"""
import io, re, datetime as dt
import pandas as pd

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

SYNONYMS = {
    "patient": ["رمز المريض", "رقم المريض", "المريض", "patient", "patientid", "patient id", "patient_id", "code", "mrn"],
    "drug": ["الدواء", "الصنف", "العلاج", "item", "drug", "medication", "product"],
    "date": ["التاريخ", "تاريخ الصرف", "date", "dispdate", "dispense date", "dispensed"],
    "qty": ["الكمية", "qty", "quantity", "units"],
    "text": ["الملاحظة", "ملاحظة", "النص", "text", "note", "notes", "details", "comment"],
    "id": ["note_id", "call_id", "id", "رقم السجل"],
}

DRUG_PATTERNS = {  # canonical names, including common brand names
    "Adalimumab 40mg pen": r"adalim|ada\s*40|humira|amgevita|hyrimoz|imraldi|hulio|yuflyma|أدال|ادال|اداليم|هيومير",
    "Etanercept 50mg pen": r"etaner|enbrel|benepali|erelzi|إيتان|ايتان|اتانير|إنبريل|انبريل",
    "Infliximab 100mg vial": r"inflix|remicade|inflectra|remsima|flixabi|zessly|إنفلك|انفلك|انفليك|إنفليك|ريميكيد",
}
UNITS = {"Adalimumab 40mg pen": "pen", "Etanercept 50mg pen": "pen", "Infliximab 100mg vial": "vial"}


def _norm(s):
    return re.sub(r"[\s_\-]+", " ", str(s).strip().lower())


# second pass, for headers nobody listed ("Patient No", "Date Given", "Call result"): a keyword inside the name
KEYWORDS = {
    "patient": ["patient", "mrn", "مريض", "المريض", "رقم الملف"],
    "drug": ["drug", "medic", "item", "product", "دواء", "صنف", "علاج"],
    "date": ["date", "when", "تاريخ"],
    "qty": ["qty", "quant", "unit", "amount", "count", "كمية", "عدد"],
    "text": ["note", "comment", "text", "detail", "remark", "result", "outcome", "ملاحظ", "تعليق", "نص", "نتيجة"],
}


def map_columns(cols):
    """Returns {role: column} for the roles found: exact synonyms first, then a keyword inside the header.
    One column never takes two roles; anything still unclear is left for the pharmacist to map by hand."""
    found = {}
    for col in cols:
        n = _norm(col)
        for role, names in SYNONYMS.items():
            if role not in found and n in {_norm(x) for x in names}:
                found[role] = col
    for role, words in KEYWORDS.items():
        if role in found:
            continue
        for col in cols:
            if col not in found.values() and any(w in _norm(col) for w in words):
                found[role] = col
                break
    return found


def norm_patient(v):
    """'p-21', 'P021', 'P 021' -> 'P-021'. Other codes are kept, trimmed and upper-cased."""
    s = str(v or "").translate(AR_DIGITS).strip()
    m = re.fullmatch(r"([A-Za-z]{1,4})\s*[-_ ]?\s*0*(\d{1,6})", s)
    return f"{m.group(1).upper()}-{int(m.group(2)):03d}" if m else s.upper()


def month_header(col):
    """'10/2026', '2026-10', 'Oct 2026', or a real Excel date header -> (2026, 10), else None."""
    if isinstance(col, (dt.date, dt.datetime, pd.Timestamp)):
        return col.year, col.month
    s = str(col).translate(AR_DIGITS).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}( 00:00:00)?", s):
        return int(s[:4]), int(s[5:7])
    for p in ("%m/%Y", "%Y-%m", "%b %Y", "%B %Y", "%m-%Y", "%Y/%m"):
        try:
            d = dt.datetime.strptime(s, p)
            return d.year, d.month
        except ValueError:
            pass
    return None


def parse_date(v, default_year_month=None):
    """Parses many date styles. Returns date or None. 'd/m' takes the year from the column."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (dt.datetime, pd.Timestamp)):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).translate(AR_DIGITS).strip()
    if not s:
        return None
    for p in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d %b %Y", "%Y/%m/%d", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(s, p).date()
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})", s)
    if m and default_year_month:
        d, mo = int(m.group(1)), int(m.group(2))
        y = default_year_month[0]
        try:
            return dt.date(y, mo, d)
        except ValueError:
            return None
    return None


def canonical_drug(name):
    """Known product -> canonical name. Unknown but non-empty -> kept as written (cleaned), so its
    patients still get gap detection. Empty -> None."""
    s = str(name or "").strip()
    if not s or s.lower() == "nan":
        return None
    for canon, pat in DRUG_PATTERNS.items():
        if re.search(pat, s.lower()):
            return canon
    return re.sub(r"\s+", " ", s)


def _csv_frame(text):
    """CSV text -> DataFrame. Hand-typed files often have an unquoted comma inside the last (text) column, so a row
    with extra fields joins them back into the last column instead of shifting or crashing; short rows are padded."""
    import csv
    rows = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
    if not rows:
        return pd.DataFrame()
    head, n = rows[0], len(rows[0])
    fixed = [(r[:n - 1] + [",".join(r[n - 1:])]) if len(r) > n else r + [""] * (n - len(r)) for r in rows[1:]]
    df = pd.DataFrame(fixed, columns=head, dtype=object)
    return df.replace({"": None})


def read_table(data, filename):
    """Bytes or path -> list of DataFrames (one per sheet)."""
    name = filename.lower()
    src = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
    if name.endswith((".xlsx", ".xls")):
        return list(pd.read_excel(src, sheet_name=None, dtype=object).values())
    if name.endswith(".csv"):
        raw = data if isinstance(data, (bytes, bytearray)) else open(data, "rb").read()
        for enc in ("utf-8-sig", "cp1256", "latin-1"):
            try:
                text = raw.decode(enc)
            except UnicodeDecodeError:
                continue
            return [_csv_frame(text)]
    raise ValueError(f"صيغة غير مدعومة: {filename}")


def classify_table(df):
    """'paper' (wide sheet with month columns), 'dispense', 'notes' or None."""
    cols = list(df.columns)
    roles = map_columns(cols)
    if "patient" in roles and sum(1 for c in cols if month_header(c)) >= 3:
        return "paper", roles
    if {"patient", "date"} <= roles.keys() and "drug" in roles:
        return "dispense", roles
    if {"patient", "date", "text"} <= roles.keys():
        return "notes", roles
    return None, roles


def columns(data, filename):
    """Column names of each sheet, for the manual mapping step in the interface."""
    return [list(map(str, df.columns)) for df in read_table(data, filename)]


def ingest(data, filename, kind_hint=None, mapping=None):
    """Returns dict(kind, dispenses, records, issues) for one file.
    mapping: optional {"kind": paper|dispense|notes, "roles": {role: column}} chosen by the user."""
    out = {"kind": None, "dispenses": [], "records": [], "issues": []}
    try:
        tables = read_table(data, filename)
    except Exception as e:  # unreadable file: report, never crash
        out["issues"].append({"file": filename, "row": None, "problem": f"تعذرت قراءة الملف: {e}"})
        return out
    for df in tables:
        df = df.dropna(how="all")
        kind, roles = classify_table(df)
        if mapping:
            df.columns = [str(c) for c in df.columns]
            kind, roles = mapping["kind"], {k: v for k, v in mapping["roles"].items() if v}
        if kind is None:
            out["issues"].append({"file": filename, "row": None,
                                  "problem": f"لم أتعرف على الأعمدة: {', '.join(map(str, df.columns))}"})
            continue
        out["kind"] = kind
        if kind == "notes":
            rec_kind = kind_hint or ("call" if "call" in filename.lower() or "اتصال" in filename else "note")
        seen = set()
        for i, row in df.iterrows():
            line = int(i) + 2
            pat = norm_patient(row.get(roles["patient"], ""))
            if not pat or pat == "NAN":
                out["issues"].append({"file": filename, "row": line, "problem": "رمز المريض ناقص"})
                continue
            if kind == "paper":
                raw_drug = row.get(roles.get("drug"), "") if "drug" in roles else ""
                drug = canonical_drug(raw_drug)
                if not drug:
                    out["issues"].append({"file": filename, "row": line, "problem": f"اسم الدواء ناقص: '{raw_drug}'"})
                elif drug not in DRUG_PATTERNS:
                    out["issues"].append({"file": filename, "row": line, "problem": f"دواء غير مدرج، حُفظ كما كُتب: '{drug}'"})
                for col in df.columns:
                    ym = month_header(col)
                    if not ym:
                        continue
                    cell = row[col]
                    d = parse_date(cell, ym)
                    if d is None:
                        if str(cell).strip() not in ("", "nan", "None"):
                            out["issues"].append({"file": filename, "row": line, "problem": f"تاريخ غير مفهوم في {col}: '{cell}'"})
                        continue
                    key = (pat, drug, d)
                    if key in seen:
                        continue
                    seen.add(key)
                    out["dispenses"].append({"patient": pat, "drug": drug, "date": d, "qty": None, "source": "paper"})
            elif kind == "dispense":
                drug = canonical_drug(row.get(roles["drug"]))
                d = parse_date(row.get(roles["date"]))
                if d is None:
                    out["issues"].append({"file": filename, "row": line, "problem": f"تاريخ غير مفهوم: '{row.get(roles['date'])}'"})
                    continue
                if not drug:
                    out["issues"].append({"file": filename, "row": line, "problem": "اسم الدواء ناقص"})
                elif drug not in DRUG_PATTERNS:
                    out["issues"].append({"file": filename, "row": line, "problem": f"دواء غير مدرج، حُفظ كما كُتب: '{drug}'"})
                q = row.get(roles["qty"]) if "qty" in roles else None
                try:
                    q = float(q)
                    if q != q:  # NaN from an empty cell
                        raise ValueError
                except (TypeError, ValueError):
                    if "qty" in roles:
                        out["issues"].append({"file": filename, "row": line, "problem": "الكمية ناقصة"})
                    q = None
                out["dispenses"].append({"patient": pat, "drug": drug, "date": d, "qty": q, "source": "system"})
            else:
                d = parse_date(row.get(roles["date"]))
                text = str(row.get(roles["text"], "") or "").strip()
                if text.lower() == "nan":
                    text = ""
                if not text:
                    out["issues"].append({"file": filename, "row": line, "problem": "سجل بلا نص"})
                rid = str(row.get(roles["id"], "") or "").strip() if "id" in roles else ""
                out["records"].append({"rec_id": rid or f"{rec_kind[0].upper()}-{filename}-{line}", "patient": pat,
                                       "kind": rec_kind, "date": d, "text": text})
    return out
