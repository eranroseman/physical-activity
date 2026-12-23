from concurrent.futures import ThreadPoolExecutor

import pytest


def test_reopen_quick_log(record, call):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    assert r["path"] == "weeks/2026-W51.md"
    reopened = call("read", path=r["path"])
    assert reopened == {"version": r["version"], "entries": [
        {"kind": "completed", "id": r["id"], "date": "2026-12-14", "type": "walk", "minutes": 20}
    ]}
    assert (record / r["path"]).read_text().startswith(f'### Completed [{r["id"]}]')


def test_same_day_walks_with_unknown_duration(record, call):
    first = call("log", date="2027-01-01", type="walk", minutes=None)
    second = call("log", date="2027-01-01", type="walk", minutes=None)
    assert first["path"] == second["path"] == "weeks/2026-W53.md"
    assert first["id"] != second["id"]
    entries = call("read", path=first["path"])["entries"]
    assert [e["id"] for e in entries] == [first["id"], second["id"]]
    assert [e["minutes"] for e in entries] == [None, None]
    assert (record / first["path"]).read_text().count("- minutes: unknown") == 2


def test_concurrent_log(record, call):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(
            lambda _: call("log", date="2026-12-14", type="walk", minutes=20), range(4)
        ))
    entries = call("read", path="weeks/2026-W51.md")["entries"]
    assert len(entries) == 4
    assert {e["id"] for e in entries} == {r["id"] for r in results}


@pytest.mark.parametrize("invalid", [
    {"minutes": -1}, {"minutes": True}, {"minutes": "20"}, {"type": " "},
    {"date": "2026-02-29"}, {"start": "25:00"}, {"notes": {}}, {"id": "private"},
])
def test_invalid_log(record, call, invalid):
    fields = {"date": "2026-12-14", "type": "walk", "minutes": 20}
    assert call("log", **(fields | invalid))["error"] == "invalid_input"
    assert not list((record / "weeks").iterdir())


def test_log_rechecks_git_protection(root, record, call):
    (root / ".gitignore").write_bytes(b"")
    assert call("log", date="2026-12-14", type="walk", minutes=20)["error"] == "unsafe_workspace"
    assert not list((record / "weeks").iterdir())
