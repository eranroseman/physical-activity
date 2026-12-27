import json
from pathlib import Path


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week"


def test_log_decide_import_and_summarize_a_week(week45, root, call):
    expected = json.loads((EXAMPLE / "expected.json").read_text(encoding="utf-8"))
    names = {key: name for name, key in week45.items()}
    period = dict(start="2026-12-14", end="2026-12-20", as_of="2026-12-20T18:00:00-06:00")

    def check(step):
        report = call("summary", **period)
        week, = report["weeks"]
        snapshot = {k: report[k] for k in ("activities", "known_minutes", "missing_durations")}
        assert all(week[k] == value for k, value in snapshot.items())
        assert snapshot | {
            "counts": week["counts"],
            "links": {names[p]: names[a] for p, a in week["links"].items()},
            "declined": [{k: names[v] for k, v in pair.items()} for pair in week["declined"]],
        } == expected[step - 1]
        return report

    check(1)
    pairing = dict(planned_id=week45["friday"], activity_id=week45["dance"])
    week = "2026-W51"
    version = call("week", week=week)["version"]
    declined = call("decide", **pairing, decision="decline", versions={week: version})
    check(2)
    call("decide", **pairing, decision="substitute", confirmed=True, versions=declined["versions"])
    check(3)

    csv = dict(file="dance.csv", source="watch")
    (root / csv["file"]).write_bytes((EXAMPLE / "dance.csv").read_bytes())
    for status, decisions, result in (("ambiguous", {"2": week45["dance"]}, "saved"),
                                      ("repeated", {}, "repeated")):
        preview = call("preview", **csv)
        row, = preview["rows"]
        assert row["status"] == status
        applied = call("apply_import", **csv, version=preview["version"], decisions=decisions)
        assert applied[result] == {"2026-W51": [week45["dance"]]}
    check(4)

    saved = call("log", date="2026-12-20", type="walk", minutes=None)
    assert saved["week"] == week
    assert call("summary", **(period | {"as_of": "invalid"})) == {"error": "invalid_input", "field": "as_of"}
    report = check(5)
    assert (report["activities"], report["known_minutes"]) == (4, 45)
    assert report["missing_durations"] == 1 and report["open"] is True
    assert call("read", section="completed")["entries"][-1]["version"] == saved["version"]
