"""Layer 7: conversation memory and the audit trail. Kept apart from the policy index on purpose."""
import json, sqlite3
from contextlib import closing
from datetime import datetime
from . import config

PATH = config.RUNTIME / "conversations.db"
with closing(sqlite3.connect(PATH)) as _c, _c:
    _c.executescript("""create table if not exists sessions(id text primary key, state text, updated text);
    create table if not exists messages(session text, turn integer, role text, text text, extra text, at text);
    create table if not exists traces(trace_id text primary key, session text, turn integer, data text, at text);
    create table if not exists ratings(session text, turn integer, score integer, at text, primary key(session, turn));""")

BLANK = dict(turn=0, lang="en", lang_fixed=False, verified=[], failed_ids=0, failed_otps=0, pending=None, lookups={}, history=[], summary="", summarised=0, mode="bot", handover_ref="", failures=0, transactional=False, completed=0)
stamp = lambda: datetime.now().isoformat(timespec="seconds")


def _run(sql, args=(), many=False):
    with closing(sqlite3.connect(PATH, timeout=10)) as c, c:
        c.row_factory = sqlite3.Row
        return c.execute(sql, args).fetchall()


def load(sid):
    r = _run("select state from sessions where id=?", (sid,))
    return {**json.loads(json.dumps(BLANK)), **(json.loads(r[0]["state"]) if r else {}), "id": sid}


def save(s):
    _run("insert or replace into sessions values(?,?,?)", (s["id"], json.dumps(s, ensure_ascii=False), stamp()))


def message(sid, turn, role, text, **extra):
    _run("insert into messages values(?,?,?,?,?,?)", (sid, turn, role, text, json.dumps(extra, ensure_ascii=False), stamp()))


def trace(tid, sid, turn, data):
    _run("insert or replace into traces values(?,?,?,?,?)", (tid, sid, turn, json.dumps(data, ensure_ascii=False, default=str), stamp()))


def rate(sid, turn, score):
    _run("insert or replace into ratings values(?,?,?,?)", (sid, turn, score, stamp()))


def query(sql, args=()):
    return [dict(r) for r in _run(sql, args)]
