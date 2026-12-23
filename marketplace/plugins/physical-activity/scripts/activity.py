"""Run one local coaching operation with a JSON request and response."""

import json
from pathlib import Path
import sys

import workspace


def dispatch(operation: str, fields: dict) -> dict:
    root = Path.cwd()
    if operation == "status" and not fields:
        return workspace.status(root)
    if operation == "setup" and not fields:
        return workspace.setup(root)
    return {"error": "invalid_input"}


def main() -> int:
    try:
        fields = json.load(sys.stdin)
        if len(sys.argv) == 2 and isinstance(fields, dict):
            result = dispatch(sys.argv[1], fields)
        else:
            result = {"error": "invalid_input"}
    except (json.JSONDecodeError, UnicodeError):
        result = {"error": "invalid_input"}
    except (workspace.UnsafeWorkspace, OSError):
        result = {"error": "unsafe_workspace"}
    print(json.dumps(result))
    return int("error" in result)


if __name__ == "__main__":
    sys.exit(main())
