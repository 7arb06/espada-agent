"""SQLite storage: one database per session so users never collide.

Role: member 3 (database). Execution tables are written only by actions.py.
"""
import json, os, sqlite3, threading, datetime as dt

LOCK = threading.RLock()  # one connection is shared by investigator threads

SCHEMA = """
CREATE TABLE IF NOT EXISTS dispenses(patient TEXT, drug TEXT, date TEXT, qty REAL, source TEXT);
CREATE TABLE IF NOT EXISTS records(rec_id TEXT PRIMARY KEY, patient TEXT, kind TEXT, date TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS issues(file TEXT, row INTEGER, problem TEXT);
CREATE TABLE IF NOT EXISTS cases(case_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, patient TEXT, drug TEXT,
  kind TEXT, detail TEXT, status TEXT, classification TEXT, cause TEXT, evidence_id TEXT, quote TEXT,
  action TEXT, reason TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS decisions(case_id INTEGER, decision TEXT, comment TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS actions(case_id INTEGER, type TEXT, detail TEXT, result TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS patient_status(patient TEXT PRIMARY KEY, status TEXT, note TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS trace(run_id TEXT, step INTEGER, tool TEXT, args TEXT, result TEXT, at TEXT);
"""


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def connect(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def reset(con):
    for t in ("dispenses", "records", "issues", "cases", "decisions", "actions", "patient_status", "trace"):
        con.execute(f"DELETE FROM {t}")
    con.commit()


def load(con, result, filename):
    con.executemany("INSERT INTO dispenses VALUES(?,?,?,?,?)",
                    [(d["patient"], d["drug"], d["date"].isoformat(), d["qty"], d["source"]) for d in result["dispenses"]])
    con.executemany("INSERT OR REPLACE INTO records VALUES(?,?,?,?,?)",
                    [(r["rec_id"], r["patient"], r["kind"], r["date"].isoformat() if r["date"] else None, r["text"])
                     for r in result["records"]])
    con.executemany("INSERT INTO issues VALUES(?,?,?)", [(i["file"], i["row"], i["problem"]) for i in result["issues"]])
    con.commit()


def rows(con, sql, args=()):
    with LOCK:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def log(con, run_id, step, tool, args, result):
    with LOCK:
        _log(con, run_id, step, tool, args, result)


def _log(con, run_id, step, tool, args, result):
    con.execute("INSERT INTO trace VALUES(?,?,?,?,?,?)",
                (run_id, step, tool, json.dumps(args, ensure_ascii=False), json.dumps(result, ensure_ascii=False)[:2000], now()))
    con.commit()


def write(con, sql, args=()):
    with LOCK:
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid
