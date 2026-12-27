import pytest


def test_resume_profile(record_id, call):
    fields = {"motivation": "Walk with friends — café", "equipment": None}
    unanswered = call("read", section="profile")["version"]
    first = call("update", section="profile", fields=fields, version=unanswered)
    assert first["section"] == "profile"
    assert first["fields"] == fields
    call("setup", confirmed=True)
    resumed = call("read", section="profile")
    assert resumed == {"fields": fields, "version": first["version"]}
    changes = {"equipment": "Boots", "barriers": "Changing shifts"}
    stale = call("update", section="profile", fields=changes, version=unanswered)
    assert stale["error"] == "conflict"
    assert call("read", section="profile") == resumed
    saved = call("update", section="profile", fields=changes, version=resumed["version"])
    assert saved["fields"] == changes
    assert call("read", section="profile") == {"fields": fields | changes, "version": saved["version"]}
    again = call("update", section="profile", fields={"equipment": "Poles"}, version=saved["version"])
    for request in ({"fields": {"equipment": "Skis"}}, {"clear": ["equipment"]}):
        assert call("update", section="profile", version=saved["version"], **request)["error"] == "conflict"
    assert call("read", section="profile") == {
        "fields": fields | changes | {"equipment": "Poles"}, "version": again["version"],
    }


def test_goal_confirmation(record_id, call):
    def goal():
        return call("read", section="goals")["fields"]

    version = call("read", section="goals")["version"]
    assert call("update", section="goals", fields={"goal": "Hike"}, version=version)["error"] == "unconfirmed"
    assert goal() == {}
    saved = call("update", section="goals", fields={"goal": "Hike"}, version=version, confirmed=True)
    change = {"section": "goals", "fields": {"goal": "Swim"}, "version": saved["version"]}
    for refusal in (False, "yes", 1):
        assert "error" in call("update", **change, confirmed=refusal)
    assert goal() == {"goal": "Hike"}
    call("update", **change, confirmed=True)
    assert goal() == {"goal": "Swim"}


def test_preferences(record_id, call):
    fields = {"activities": "Walks", "check_in_day": 6, "check_in_time": "17:30"}
    version = call("read", section="preferences")["version"]
    saved = call("update", section="preferences", fields=fields, version=version)
    assert call("read", section="preferences")["fields"] == fields
    reminders = {"daily_reminders": True, "reminder_time": "08:30"}
    call("update", section="preferences", fields=reminders, version=saved["version"])
    assert call("read", section="preferences")["fields"] == fields | reminders


@pytest.mark.parametrize(("section", "fields"), [
    ("../profile", {"motivation": "Outdoors"}), ("profile", {"transcript": "private"}),
    ("profile", {}), ("profile", {"equipment": 1}), ("profile", {"goal": "Hike"}),
    ("preferences", {"check_in_day": 8}), ("preferences", {"check_in_time": "25:00"}),
    ("preferences", {"daily_reminders": "false"}), ("preferences", {"invitations": {}}),
])
def test_invalid_update(record_id, call, section, fields):
    version = call("read", section="profile")["version"]
    assert call("update", section=section, fields=fields, version=version)["error"] == "invalid_input"
    overview = call("read")
    assert overview["profile"] == overview["preferences"] == []


def test_same_day_reflections(record_id, call):
    day = "2026-12-14"
    walk = call("log", date=day, type="walk", minutes=20)
    first = call("reflect", date=day, text="I liked the view.", activity_id=walk["id"])
    second = call("reflect", date=day, text="Next time,\nI'll take a friend.")
    assert first["fields"] == {"date": day, "text": "I liked the view.", "activity_id": walk["id"]}
    assert first["id"] != second["id"]
    assert call("read", section="reflections") == {"entries": [
        {"id": first["id"], "date": day, "text": "I liked the view.", "activity_id": walk["id"],
         "version": first["version"]},
        {"id": second["id"], "date": day, "text": "Next time,\nI'll take a friend.",
         "version": second["version"]},
    ]}


@pytest.mark.parametrize("invalid", [
    {"date": "2026-02-29"}, {"text": " "}, {"text": None}, {"activity_id": 5},
    {"activity_id": "a-00000000-0000-4000-8000-000000000000"},
])
def test_invalid_reflection(record_id, call, invalid):
    assert call("reflect", **({"date": "2026-12-14", "text": "Fun"} | invalid))["error"] == "invalid_input"
    assert call("read", section="reflections")["entries"] == []


def test_goal_cannot_be_skipped_but_can_be_cleared(record_id, call):
    version = call("read", section="goals")["version"]
    saved = call("update", section="goals", version=version, fields={"goal": "Walk"}, confirmed=True)
    change = {"section": "goals", "version": saved["version"], "confirmed": True}
    for value in (None, " "):
        assert call("update", **change, fields={"goal": value}) == {"error": "invalid_input", "field": "goal"}
    assert call("read", section="goals")["fields"] == {"goal": "Walk"}
    call("update", **change, clear=["goal"])
    assert call("read", section="goals")["fields"] == {}
