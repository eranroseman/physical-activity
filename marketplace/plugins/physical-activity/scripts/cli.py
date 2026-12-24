"""Run one local coaching operation with a JSON request and response."""

import json
from pathlib import Path
import sys

import archive
import imports
import completed
import plans
import profile
import progress
import storage
import reminders
import workspace


OPERATIONS = {
    "status": workspace.status,
    "setup": workspace.setup,
    "log": completed.log,
    "read": storage.read,
    "correct": completed.correct,
    "update": profile.update,
    "reflect": profile.reflect,
    "plan": plans.plan,
    "revise": plans.revise,
    "week": plans.week,
    "decide": plans.decide,
    "outcomes": plans.outcomes,
    "preview": imports.preview,
    "apply_import": imports.apply_import,
    "summary": progress.summary,
    "due": reminders.due,
    "reserve": reminders.reserve,
    "acknowledge": reminders.acknowledge,
    "review": profile.review,
    "export": archive.export,
    "deletion_preview": archive.deletion_preview,
    "delete_record": archive.delete_record,
}


def dispatch(operation: str, fields: dict) -> dict:
    if operation not in OPERATIONS:
        return {"error": "invalid_input"}
    return OPERATIONS[operation](Path.cwd(), **fields)


def main() -> int:
    try:
        fields = json.load(sys.stdin)
        if len(sys.argv) == 2 and isinstance(fields, dict):
            result = dispatch(sys.argv[1], fields)
        else:
            result = {"error": "invalid_input"}
    except (storage.RecordError, workspace.RecordStateError) as error:
        result = error.response
    except (ValueError, TypeError):
        result = {"error": "invalid_input"}
    except (workspace.UnsafeWorkspace, OSError):
        result = {"error": "unsafe_workspace"}
    print(json.dumps(result))
    return int("error" in result)


if __name__ == "__main__":
    sys.exit(main())
