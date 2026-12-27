"""Preview and apply one CSV against a consistent snapshot of the record."""

from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
import os
import re
from sqlite3 import Connection
import stat

import entries
from fields import FieldError, new_id, validate, week_of
from history import PlanningHistory
import matching
import record


REQUIRED = {"date", "type", "duration"}
OPTIONAL = {"intensity", "start", "notes", "source_id"}


def _parse(data: bytes, source: str) -> list[dict]:
    try:
        reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        header = [name.strip() for name in next(reader, [])]
    except (csv.Error, UnicodeDecodeError):
        raise record.RecordError("invalid_csv", line=1) from None
    columns = set(header)
    if len(columns) != len(header) or not REQUIRED <= columns <= REQUIRED | OPTIONAL:
        raise record.RecordError("invalid_csv", line=1)
    occurrences = Counter()
    rows = []
    while True:
        line = reader.line_num + 1
        row = {"line": line, "status": "invalid"}
        try:
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            fields = {key: value.strip() for key, value in zip(header, cells, strict=False) if value.strip()}
            row["week"] = week_of(fields.get("date", ""))
            if not REQUIRED <= fields.keys():
                raise ValueError
            duration = fields.pop("duration", "")
            if len(header) != len(cells) or not re.fullmatch("[0-9]+", duration):
                raise ValueError
            fields["minutes"] = int(duration)
            source_id = fields.pop("source_id", None)
            for name, value in fields.items():
                validate(name, value)
        except (csv.Error, ValueError):
            rows.append(row)
            continue
        normalized = json.dumps(fields, sort_keys=True).encode()
        fingerprint = sha256(normalized).hexdigest()
        origin = {"source": source, "fingerprint": fingerprint, "occurrence": 1}
        if source_id:
            origin["source_id"] = source_id
        else:
            occurrences[fingerprint] += 1
            origin["occurrence"] = occurrences[fingerprint]
        row.update(fields=fields, provenance=origin, status="new")
        rows.append(row)
    return rows


def _open_csv(path: str, flags: int) -> int:
    # A FIFO could otherwise hold the write lock while waiting for a writer.
    return os.open(path, flags | getattr(os, "O_NONBLOCK", 0))


def _offer(db: Connection, file: str, source: str):
    if not isinstance(file, str) or "\0" in file:
        raise FieldError("file")
    if not isinstance(source, str) or not source.strip():
        raise FieldError("source")
    try:
        with open(os.path.expanduser(file), "rb", opener=_open_csv) as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise record.RecordError("invalid_csv")
            data = stream.read()
    except OSError:
        raise record.RecordError("invalid_csv") from None

    parsed = _parse(data, source)
    history = PlanningHistory(db)
    activities = {item["id"]: item for item in history.completed("0001-01-01", "9999-12-31")}
    sources = db.execute(
        "SELECT activity_id, source_id, fingerprint, occurrence FROM sources WHERE source = ? ORDER BY rowid",
        (source,),
    )
    rows = matching.match(parsed, activities, sources)
    weeks = {row["week"] for row in rows if "week" in row}
    targets = {key: week_of(activities[key]["date"]) for row in rows for key in row["matches"]}
    versions = {week: history.version(week) for week in weeks.union(targets.values())}
    shown = [{key: value for key, value in row.items() if key != "provenance"} for row in rows]
    version = record.version([sha256(data).hexdigest(), source, shown, versions])
    return {"rows": shown, "version": version}, rows, targets


@record.read
def preview(db: Connection, *, file: str, source: str) -> dict:
    offer, _, _ = _offer(db, file, source)
    return offer


@record.write
def apply_import(db: Connection, *, file: str, source: str, version: str, decisions: dict) -> dict:
    offer, rows, targets = _offer(db, file, source)
    entries.check_version(offer["version"], version)
    candidates = {str(row["line"]): row["matches"] for row in rows}
    if not isinstance(decisions, dict):
        raise FieldError("decisions")
    for number, choice in decisions.items():
        if number not in candidates or choice != "new" and choice not in candidates[number]:
            raise FieldError("decisions")

    result = {"saved": {}, "repeated": {}, "unresolved": {}}
    resolved = {}
    for row in rows:
        line = row["line"]
        choice = decisions.get(str(line))
        if row["status"] == "repeated":
            if row["matches"]:
                key = row["matches"][0]
                result["repeated"].setdefault(targets[key], []).append(key)
                continue
            if row["same_as"] in resolved:
                week, key = resolved[row["same_as"]]
                result["repeated"].setdefault(week, []).append(key)
                continue
        elif choice and row["status"] != "invalid":
            if choice == "new":
                key = entries.add_activity(db, row["fields"])
                week = row["week"]
            else:
                key, week = choice, targets[choice]
            origin = row["provenance"]
            db.execute(
                "INSERT INTO sources (id, activity_id, source, source_id, fingerprint, occurrence) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (new_id("i"), key, source, origin.get("source_id"), origin["fingerprint"], origin["occurrence"]),
            )
            resolved[line] = week, key
            saved = result["saved"].setdefault(week, [])
            if key not in saved:
                saved.append(key)
            continue
        result["unresolved"].setdefault(row.get("week", "unknown"), []).append(line)
    return result
