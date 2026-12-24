"""Save onboarding answers and the person's self-reflections."""

from pathlib import Path

import record
import workspace


@record.write
def update(root: Path, *, section: str, fields: dict, version: str, confirmed: bool = False) -> dict:
    path = f"{section}.md"
    if path not in workspace.RECORDS or not isinstance(fields, dict) or not fields:
        raise ValueError
    if fields.keys() - record.FIELDS[section] or fields.keys() & {"invitations", "reservations"}:
        raise ValueError
    if not isinstance(version, str) or type(confirmed) is not bool:
        raise ValueError
    if section == "goals" and not confirmed:
        return {"error": "unconfirmed"}
    document = record.load(root, path)
    if not document.entries:
        document.entries.append(record.entry(section))
    settings = document.entries[0]
    # Older records may still hold postponements from before the opt-out.
    if "daily_reminders" in fields and (not fields["daily_reminders"] or not settings.get("daily_reminders")):
        for field in ("invitations", "reservations"):
            history = settings.get(field, {})
            for key in list(history):
                if key.startswith("daily/") and history[key] is not None:
                    del history[key]
    settings.update(fields)
    saved = record.save(root, document, version)
    return {"path": path, "version": saved, "fields": fields}


@record.write
def reflect(root: Path, *, date: str, text: str, activity_id: str | None = None) -> dict:
    record.validate("date", date)
    path = f"reflections/{date}.md"
    document = record.load(root, path)
    fields = {"date": date, "text": text}
    if activity_id is not None:
        fields["activity_id"] = activity_id
    reflection = record.entry("reflection", **fields)
    document.entries.append(reflection)
    version = record.save(root, document, document.version)
    return {"id": reflection["id"], "path": path, "version": version, "fields": fields}


@record.write
def review(root: Path, *, week: str, answers: dict, complete: bool, version: str) -> dict:
    record.validate("answers", answers)
    if not isinstance(version, str):
        raise ValueError
    document = record.load(root, f"weeks/{week}.md")
    item = next((i for i in document.entries if i["kind"] == "review"), None)
    if item is None:
        item = record.entry("review", answers={})
        document.entries.append(item)
    item["answers"].update(answers)
    item["complete"] = complete
    return {"path": document.path, "version": record.save(root, document, version)}
