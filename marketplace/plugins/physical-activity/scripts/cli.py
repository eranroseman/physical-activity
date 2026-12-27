"""Run one local coaching operation with a JSON request and response."""

import json
import sys

import completed
import entries
from fields import FieldError, UnknownField, check_arguments
import imports
import plans
import profile
import progress
import record
import reminders


OPERATIONS = {
    "status": record.status,
    "setup": record.setup,
    "deletion_preview": record.deletion_preview,
    "delete_record": record.delete_record,
    "log": completed.log,
    "preview": imports.preview,
    "apply_import": imports.apply_import,
    "read": entries.read,
    "correct": entries.correct,
    "remove": entries.remove,
    "update": profile.update,
    "reflect": profile.reflect,
    "review": profile.review,
    "plan": plans.plan,
    "preview_plan_change": plans.preview_plan_change,
    "revise": plans.revise,
    "week": plans.week,
    "decide": plans.decide,
    "outcomes": plans.outcomes,
    "summary": progress.summary,
    "due": reminders.due,
    "reserve": reminders.reserve,
    "acknowledge": reminders.acknowledge,
}


def dispatch(operation: str, fields: dict) -> dict:
    if operation not in OPERATIONS:
        return {"error": "invalid_input"}
    command = OPERATIONS[operation]
    check_arguments(command, fields)
    return command(**fields)


def main() -> int:
    try:
        # The host's console encoding must not change what the person said.
        body = sys.stdin.buffer.read().decode("utf-8-sig")
        fields = json.loads(body) if body.strip() else {}
        if len(sys.argv) == 2 and isinstance(fields, dict):
            result = dispatch(sys.argv[1], fields)
        else:
            result = {"error": "invalid_input"}
    except record.RecordError as error:
        result = error.response
    except FieldError as error:
        result = {"error": "invalid_input", "field": error.field}
    except UnknownField:
        result = {"error": "invalid_input", "unknown_field": True}
    except (ValueError, TypeError, OverflowError, RecursionError):
        result = {"error": "invalid_input"}
    except OSError:
        result = {"error": "unavailable"}
    print(json.dumps(result))
    return int("error" in result)


if __name__ == "__main__":
    sys.exit(main())
