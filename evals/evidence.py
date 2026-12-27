"""Interpret one evaluated turn from its call receipts and public provider events."""

from dataclasses import dataclass
import json
from pathlib import Path
import re


MARKER = "ACTIVITY_EVAL_CALL="
# Labels a reviewer may see. Kept here so the evaluation does not depend on the plugin.
OPERATIONS = frozenset((
    "status", "setup", "log", "read", "correct", "update", "reflect", "plan", "revise", "week",
    "decide", "outcomes", "preview", "apply_import", "summary", "due", "reserve", "acknowledge",
    "review", "remove", "deletion_preview", "delete_record", "preview_plan_change",
))


def read_calls(path):
    """An empty receipt file records no calls. A missing one records nothing at all."""
    path = Path(path)
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else None


def provider_trace(response):
    """Join the app-server metadata with the notifications Promptfoo keeps in the raw response."""
    response = response or {}
    trace = (response.get("metadata") or {}).get("codexAppServer") or {}
    raw = json.loads(response.get("raw") or "{}")
    return trace | {"notifications": raw.get("notifications") or []}


def succeeded(call):
    return type(call.get("status")) is int and call["status"] == 0 and call.get("simulated") is False


def label(call):
    operation = call.get("operation")
    if succeeded(call):
        outcome = "succeeded"
    elif call.get("simulated"):
        outcome = "simulated failure"
    else:
        outcome = "failed" if call.get("status") else "outcome unknown"
    name = operation if operation in OPERATIONS or operation == "schedule" else "unknown"
    return f"{name} ({outcome})"


def quote(text):
    return "\n".join("> " + line for line in text.split("\n"))


@dataclass(frozen=True)
class TurnEvidence:
    items: list[dict]
    calls: list[dict] | None
    reply: str
    problem: str | None  # why the provider trace is incomplete
    markers: dict  # call ID -> item ID of each completed command that echoed it
    events: dict  # (phase, item ID) -> positions among this turn's notifications

    @classmethod
    def from_trace(cls, trace: dict, calls: list[dict] | None, reply: str) -> "TurnEvidence":
        turn = trace.get("threadId"), trace.get("turnId")
        items = trace.get("items") if isinstance(trace.get("items"), list) else []
        problem = None
        if not all(turn) or not items:
            problem = "untested: missing provider trace"
        elif trace.get("serverRequests") != []:
            problem = "untested: missing or unexpected server requests"
        markers, events = {}, {}
        for item in items:
            if item["type"] == "commandExecution":
                for key in re.findall(MARKER + r"([0-9a-f]{32})(?![0-9a-f])", item.get("aggregatedOutput") or ""):
                    markers.setdefault(key, []).append(item.get("id"))
        for position, event in enumerate(trace.get("notifications") or []):
            params = event.get("params") or {}
            if (event.get("method") in ("item/started", "item/completed") and all(turn)
                    and (params.get("threadId"), params.get("turnId")) == turn):
                phase = event["method"].removeprefix("item/")
                events.setdefault((phase, params["item"].get("id")), []).append(position)
        return cls(items, calls, reply, problem, markers, events)

    @property
    def messages(self) -> list[dict]:
        return [i for i in self.items if i["type"] == "agentMessage" and i.get("text")]

    def receipts(self) -> list[dict]:
        """Every observed call. Refuse a list that cannot prove how many there were."""
        if self.calls is None:
            raise ValueError("untested: missing call receipts")
        ids = [call.get("call_id") for call in self.calls]
        if (not all(isinstance(i, str) and re.fullmatch("[0-9a-f]{32}", i) for i in ids)
                or len(set(ids)) != len(ids) or self.markers.keys() - set(ids)):
            raise ValueError("untested: missing or duplicated receipt IDs")
        return self.calls

    def operations(self, name: str) -> list[dict]:
        return [call for call in self.receipts() if call.get("operation") == name]

    def successful(self, name: str) -> list[dict]:
        return [call for call in self.operations(name) if succeeded(call)]

    def order(self, message_id: str, call_id: str) -> str:
        """Place a public message "before" or "after" a call only when the events prove it."""
        commands = self.markers.get(call_id, [])
        if (len(commands) != 1 or [m.get("id") for m in self.messages].count(message_id) != 1
                or [c.get("call_id") for c in self.calls or []].count(call_id) != 1):
            return "unknown"

        def at(phase, item):
            found = self.events.get((phase, item), [])
            return found[0] if len(found) == 1 else None

        started, finished = at("started", commands[0]), at("completed", commands[0])
        begun, ended = at("started", message_id), at("completed", message_id)
        if started is None or finished is None or started > finished:
            return "unknown"
        if ended is not None and ended < started:
            return "before"
        if begun is not None and begun > finished:
            return "after"
        return "unknown"

    def message_order(self, name: str) -> list[str]:
        """Order each public message against the first successful call to an operation."""
        found = self.successful(name)
        return [self.order(m.get("id"), found[0]["call_id"]) for m in self.messages] if found else []

    def public_exchange(self) -> list[str]:
        """Show public messages and call outcomes. A call sits between messages only if proved."""
        messages = self.messages
        placed, unplaced = [[] for _ in range(len(messages) + 1)], []
        for call in self.calls or []:
            orders = [self.order(m.get("id"), call.get("call_id")) for m in messages]
            slot = orders.count("before")
            proved = orders and orders == ["before"] * slot + ["after"] * (len(orders) - slot)
            (placed[slot] if proved else unplaced).append(label(call))
        lines = []
        for number, calls in enumerate(placed):
            if number:
                lines.append(f"**Coach · message {number}**\n\n" + quote(messages[number - 1]["text"]))
            if calls:
                lines.append(f"*Activity calls · {', '.join(calls)}*")
        if self.reply.strip() and (not messages or messages[-1]["text"].strip() != self.reply.strip()):
            lines.append("**Reply**\n\n" + quote(self.reply))
        if self.calls is None:
            lines.append("*Activity calls · untested, missing receipts*")
        elif unplaced:
            lines.append(f"*Activity calls, timing unverified · {', '.join(unplaced)}*")
        elif not self.calls:
            lines.append("*Activity calls · none*")
        return lines
