import pytest


def test_resume_profile(record, call):
    fields = {"motivation": "Walk with friends", "equipment": None}
    first = call("update", section="profile", fields=fields, version="missing")
    assert first["path"] == "profile.md"
    assert first["fields"] == fields
    path = record / "profile.md"
    note = "\n### My notes\r\nCafé after walking!\r\n".encode()
    original = path.read_bytes() + note
    path.write_bytes(original)
    call("setup")
    assert path.read_bytes() == original
    assert call("read", path="profile.md")["entries"][0]["motivation"] == "Walk with friends"
    resumed = call("read", path="profile.md")
    answer, = resumed["entries"]
    assert answer["equipment"] is None
    assert "barriers" not in answer
    changes = {"equipment": "Boots", "barriers": "Changing shifts"}
    stale = call("update", section="profile", fields=changes, version=first["version"])
    assert stale["error"] == "conflict"
    assert path.read_bytes() == original
    saved = call("update", section="profile", fields=changes, version=resumed["version"])
    assert saved["fields"] == changes
    assert call("read", path="profile.md") == {
        "entries": [answer | changes], "version": saved["version"],
    }
    assert path.read_bytes().endswith(note)


def test_goal_confirmation(record, call):
    assert call("update", section="goals", fields={"goal": "Hike"}, version="missing")["error"] == "unconfirmed"
    assert not (record / "goals.md").exists()
    saved = call("update", section="goals", fields={"goal": "Hike"}, version="missing", confirmed=True)
    change = {"section": "goals", "fields": {"goal": "Swim"}, "version": saved["version"]}
    for refusal in (False, "yes", 1):
        assert "error" in call("update", **change, confirmed=refusal)
    assert call("read", path="goals.md")["entries"][0]["goal"] == "Hike"
    call("update", **change, confirmed=True)
    assert call("read", path="goals.md")["entries"][0]["goal"] == "Swim"


def test_preferences(record, call):
    fields = {"activities": "Walks", "check_in_day": 6, "check_in_time": "17:30"}
    saved = call("update", section="preferences", fields=fields, version="missing")
    first, = call("read", path="preferences.md")["entries"]
    assert first == {"id": first["id"], "kind": "preferences", **fields}
    reminders = {"daily_reminders": True, "reminder_time": "08:30"}
    call("update", section="preferences", fields=reminders, version=saved["version"])
    assert call("read", path="preferences.md")["entries"] == [first | reminders]


@pytest.mark.parametrize(("section", "fields"), [
    ("../profile", {"motivation": "Outdoors"}), ("profile", {"transcript": "private"}),
    ("profile", {}), ("profile", {"equipment": 1}), ("profile", {"goal": "Hike"}),
    ("preferences", {"check_in_day": 8}), ("preferences", {"check_in_time": "25:00"}),
    ("preferences", {"daily_reminders": "false"}),
])
def test_invalid_update(record, call, section, fields):
    assert call("update", section=section, fields=fields, version="missing") == {"error": "invalid_input"}
    assert not list(record.glob("*.md"))


def test_same_day_reflections(record, call):
    day = "2026-12-14"
    walk = call("log", date=day, type="walk", minutes=20)
    first = call("reflect", date=day, text="I liked the view.", activity_id=walk["id"])
    second = call("reflect", date=day, text="Next time,\nI'll take a friend.")
    assert first["fields"] == {"date": day, "text": "I liked the view.", "activity_id": walk["id"]}
    assert first["path"] == second["path"] == "reflections/2026-12-14.md"
    assert first["id"] != second["id"]
    assert call("read", path=second["path"]) == {"version": second["version"], "entries": [
        {"kind": "reflection", "id": first["id"], "date": day,
         "text": "I liked the view.", "activity_id": walk["id"]},
        {"kind": "reflection", "id": second["id"], "date": day,
         "text": "Next time,\nI'll take a friend."},
    ]}


def test_reflection_date_must_match_its_file(record, call):
    path = call("reflect", date="2026-12-14", text="Fun")["path"]
    edited = (record / path).read_text().replace("2026-12-14", "2026-12-15")
    (record / path).write_text(edited)
    assert call("read", path=path) == {"error": "invalid_record", "path": path, "line": 2}
    assert (record / path).read_text() == edited


def test_invalid_reflection(record, call):
    for fields in ({"date": "2026-02-29"}, {"text": " "}, {"activity_id": "a-missing"}):
        assert "error" in call("reflect", **({"date": "2026-12-14", "text": "Fun"} | fields))
    assert not list((record / "reflections").iterdir())


def test_reflection_cannot_link_to_an_activity_outside_weekly_files(record, call):
    path = "reflections/2026-12-14.md"
    (record / path).write_text(
        "### Completed [a-c8b82a94-b48c-493b-be94-e777da964c6e]\n"
        "- date: 2026-12-14\n- type: walk\n- minutes: 20\n"
    )
    assert call("read", path=path) == {"error": "invalid_record", "path": path, "line": 1}
