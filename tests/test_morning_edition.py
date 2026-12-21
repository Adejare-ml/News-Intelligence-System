"""Which runs build and send the Morning Brief (scripts/morning_edition.py)."""
import importlib.util
import json
import pathlib
from datetime import datetime, timezone

import pytest

PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "morning_edition.py"
spec = importlib.util.spec_from_file_location("morning_edition", PATH)
me = importlib.util.module_from_spec(spec)
spec.loader.exec_module(me)

MORNING, BACKUP, AFTERNOON, EVENING, NIGHT = "11 7 * * *", "37 8 * * *", "11 13 * * *", "11 17 * * *", "11 23 * * *"
SENT_TODAY = {"edition": "20261221-13100", "sent_day": "2026-12-21"}
SENT_YESTERDAY = {"edition": "20261220-13000", "sent_day": "2026-12-20"}


def utc(hour, minute=11, day=21):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


@pytest.mark.parametrize("schedule,marker,now,expected", [
    (MORNING, SENT_YESTERDAY, utc(7), True),         # the normal morning run
    (MORNING, SENT_YESTERDAY, utc(19, 20), True),    # GitHub's cron hours late: still the brief
    (MORNING, SENT_TODAY, utc(16, 15), False),       # late cron after the backup sent it
    (BACKUP, SENT_YESTERDAY, utc(8, 37), True),      # 07:11 was dropped (21 Dec 2026)
    (BACKUP, SENT_TODAY, utc(8, 37), False),
    (AFTERNOON, SENT_YESTERDAY, utc(13), True),      # a late brief rather than none
    (AFTERNOON, SENT_TODAY, utc(13), False),
    (AFTERNOON, SENT_YESTERDAY, utc(16, 59), True),  # 17:59 Lagos: last chance
    (EVENING, SENT_YESTERDAY, utc(17), False),       # 18:11 Lagos: too late for a morning brief
    (NIGHT, SENT_YESTERDAY, utc(1, 58, day=22), False),  # late 23:11 run after midnight
    (MORNING, None, utc(7), True),                   # no marker yet
    (BACKUP, {"edition": "preview"}, utc(8, 37), True),
])
def test_scheduled_runs(schedule, marker, now, expected):
    assert me.decide("schedule", schedule, "", marker, now)[0] is expected


def test_the_day_is_lagos_time():
    # 23:30 UTC on the 21st is 00:30 on the 22nd in Lagos: the brief sent
    # then counts for the 22nd, like the send API's one-a-day rule.
    sent = {"edition": "20261221-13100", "sent_day": "2026-12-22"}
    assert me.decide("schedule", MORNING, "", sent, utc(7, day=22))[0] is False
    assert me.decide("schedule", MORNING, "", sent, utc(7, day=23))[0] is True


def test_old_markers_fall_back_to_the_edition_date():
    assert me.sent_day({"edition": "20261202-12933"}) == "2026-12-02"
    assert me.sent_day({"edition": "20261202-12933", "sent_day": "2026-12-03"}) == "2026-12-03"
    assert me.sent_day({"edition": "preview"}) == "" and me.sent_day(None) == "" and me.sent_day([]) == ""


@pytest.mark.parametrize("event,email_input,expected", [
    ("workflow_dispatch", "true", True),    # a person, the Worker or the watchdog asked
    ("workflow_dispatch", "false", False),  # catch-up and other manual runs stay quiet
    ("workflow_dispatch", "", False),
    ("push", "", False),
])
def test_manual_runs_follow_the_tickbox(event, email_input, expected):
    # Even when today's brief went out: a person who ticks it means it.
    assert me.decide(event, "", email_input, SENT_TODAY, utc(13))[0] is expected


def test_cli_reads_the_marker(tmp_path, capsys):
    marker = tmp_path / "last_edition.json"
    marker.write_text(json.dumps(SENT_TODAY))
    args = ["--event", "schedule", "--schedule", BACKUP, "--now", "2026-12-21T08:37:00Z"]
    me.main(args + ["--marker", str(marker)])
    assert capsys.readouterr().out.startswith("edition=false\nreason=")
    me.main(args + ["--marker", str(tmp_path / "missing.json")])
    assert capsys.readouterr().out.startswith("edition=true\nreason=")
    marker.write_text("{not json")
    me.main(args + ["--marker", str(marker)])
    assert capsys.readouterr().out.startswith("edition=true\n")
