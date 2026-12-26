import json
import os
import pathlib
import sqlite3

from . import agency

PATH = pathlib.Path(os.environ.get("DESK_DATA", pathlib.Path(__file__).parent.parent / "data")) / "enquiries.db"


def _open():
    PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(PATH)
    db.execute("create table if not exists enquiry(id integer primary key, at text, seconds int, ended text, record text, lines text)")
    return db


def save(call, seconds):
    """Unfinished calls are kept too: half an enquiry is still somebody to call back."""
    db = _open()
    with db:
        row = db.execute("insert into enquiry(at,seconds,ended,record,lines) values(?,?,?,?,?)",
                         (agency.now().isoformat(timespec="minutes"), int(seconds), call.reason,
                          json.dumps(call.enquiry.view()), json.dumps(call.lines, ensure_ascii=False))).lastrowid
    db.close()
    return row


def latest(count=100):
    db = _open()
    rows = db.execute("select id,at,seconds,ended,record from enquiry order by id desc limit ?", (count,)).fetchall()
    db.close()
    return [{"id": i, "at": at, "seconds": s, "ended": e, **json.loads(r)} for i, at, s, e, r in rows]
