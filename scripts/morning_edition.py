"""
Decide whether a pipeline run builds and sends the Morning Brief edition.

    python3 scripts/morning_edition.py --event "$EVENT" --schedule "$SCHEDULE" \\
        --email-input "$INPUT" \\
        --marker backend/app/static/data/digests/last_edition.json >> "$GITHUB_OUTPUT"

Prints `edition=true|false` and `reason=...`, ready for $GITHUB_OUTPUT.

The edition used to come only from the "11 7" cron or a run started with
email_edition ticked. On 21 Dec 2026 GitHub dropped that cron and both of
the watchdog's morning checks, and no Morning Brief went out at all. Now:

  - A run started with email_edition is the edition (a person, the
    Cloudflare Worker or the watchdog asked for it). Other manual runs,
    catch-ups included, are not.
  - A scheduled run is not the edition when today's edition was already
    sent. "Today" is the Lagos day, the day the send API allows one send
    in, and the day scripts/record_sent_edition.py stamps as `sent_day`
    after a send succeeds. So a late "11 7" cron that arrives after the
    brief went out no longer builds a second edition and owner email.
  - Otherwise the "11 7" cron is the edition however late GitHub delivers
    it, as before; and any other scheduled run between 08:00 and 17:59
    Lagos time (the "37 8" backup cron, or the 13:11 run) is too, so a
    dropped morning cron means a late brief instead of none.

If a send fails, nothing is recorded, so the next scheduled run in that
window tries again. Standalone (json only): the guard job installs nothing.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

# Nigeria keeps West Africa Time all year: no daylight saving.
LAGOS = timezone(timedelta(hours=1), "WAT")
MORNING_SLOT = "11 7 * * *"
# Lagos hours in which any scheduled run may send a missed brief: 08:00
# (the morning slot) to 17:59. Later than that it is not a morning brief.
FIRST_HOUR, LAST_HOUR = 8, 17


def sent_day(marker: Optional[Dict[str, Any]]) -> str:
    """The Lagos day (YYYY-MM-DD) the last edition was sent, or ""."""
    marker = marker if isinstance(marker, dict) else {}
    day = str(marker.get("sent_day") or "")
    if len(day) == 10 and day[4] == day[7] == "-" and day.replace("-", "").isdigit():
        return day
    # Markers from before sent_day existed: the edition id starts with the
    # day it was built, which is the day it was sent unless a send failed.
    edition = str(marker.get("edition") or "")[:8]
    if len(edition) == 8 and edition.isdigit():
        return f"{edition[:4]}-{edition[4:6]}-{edition[6:]}"
    return ""


def decide(event: str, schedule: str, email_input: str,
           marker: Optional[Dict[str, Any]], now: datetime) -> Tuple[bool, str]:
    if str(email_input).strip().lower() in ("true", "1"):
        return True, "started with email_edition"
    if event != "schedule":
        return False, f"{event or 'manual'} run without email_edition"
    lagos = now.astimezone(LAGOS)
    today = lagos.strftime("%Y-%m-%d")
    if sent_day(marker) == today:
        return False, f"today's Morning Brief already went out ({today})"
    if schedule.strip() == MORNING_SLOT:
        return True, "the Morning Brief slot"
    if FIRST_HOUR <= lagos.hour <= LAST_HOUR:
        return True, f"no Morning Brief sent yet today ({today}); this run sends it late"
    return False, f"{lagos:%H:%M} Lagos is outside {FIRST_HOUR:02d}:00-{LAST_HOUR:02d}:59 for a late brief"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--event", default="")
    parser.add_argument("--schedule", default="")
    parser.add_argument("--email-input", default="")
    parser.add_argument("--marker", default="")
    parser.add_argument("--now", help="ISO time to judge from (default: now); for tests")
    args = parser.parse_args(argv)
    marker = None
    if args.marker:
        try:
            with open(args.marker, encoding="utf-8") as f:
                marker = json.load(f)
        except (OSError, ValueError):
            marker = None
    if args.now:
        now = datetime.fromisoformat(args.now.replace("Z", "+00:00"))
    else:
        now = datetime.now(timezone.utc)
    edition, reason = decide(args.event, args.schedule, args.email_input, marker, now)
    print(f"edition={'true' if edition else 'false'}")
    print(f"reason={reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
