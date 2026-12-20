"""Check which API keys work, without printing any of them.

    python scripts/check_keys.py

Reads the keys the way the pipeline does (environment variables, else the
project's .env), asks each configured LLM provider whether it answers (the
same check the pipeline runs at the start of every run, see
backend/app/services/llm_router.py), and checks the Guardian key with one
search. Prints one line per key: accepted, or rejected with the status code
the provider gave. Never prints a key or an error's text.

The "Check API keys" workflow runs this with the repository's secrets, which
is how to tell whether the secrets GitHub Actions actually sees are good.

Exit code 1 when a configured key is rejected, 0 otherwise.
"""
from __future__ import annotations

import logging
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)  # so the settings find .env

from backend.app.core.config import settings  # noqa: E402
from backend.app.services import llm_router  # noqa: E402
from backend.app.services.llm import LLMService  # noqa: E402

GUARDIAN_URL = "https://content.guardianapis.com/search"


def check_guardian() -> tuple:
    """(configured, accepted, detail)."""
    key = (settings.GUARDIAN_API_KEY or "").strip()
    if not key:
        return False, False, "not configured"
    import requests

    try:
        response = requests.get(GUARDIAN_URL, params={"api-key": key, "page-size": 1}, timeout=15)
    except requests.RequestException as exc:
        return True, True, f"unreachable ({type(exc).__name__}); not verified"
    if response.status_code == 200:
        return True, True, "accepted"
    return True, False, f"rejected (HTTP {response.status_code})"


def main() -> int:
    # Quiet: the SDKs log request URLs at INFO, and a Guardian URL carries its key.
    logging.basicConfig(level=logging.WARNING)
    status = LLMService.check_providers()
    rows = []
    rejected = False
    for p in status["providers"]:
        if not p["configured"]:
            rows.append((llm_router.NAMES[p["name"]], "-", "not configured", ""))
            continue
        rejected = rejected or not p["available"]
        rows.append((llm_router.NAMES[p["name"]], "OK" if p["available"] else "NO", p["detail"], p["model"] or ""))
    configured, accepted, detail = check_guardian()
    rows.append(("Guardian", ("OK" if accepted else "NO") if configured else "-", detail, ""))
    rejected = rejected or (configured and not accepted)

    width = max(len(r[0]) for r in rows)
    for name, state, why, model in rows:
        print(f"{name:<{width}}  {state:<3} {why}" + (f"  [model {model}]" if model else ""))
    print()
    for task, label in llm_router.TASK_NAMES.items():
        chain = ", ".join(llm_router.NAMES[p] for p in status["tasks"][task]) or "none"
        print(f"{label}: {chain}")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### API key check\n\n| Key | OK | Detail | Model |\n|---|---|---|---|\n")
            for name, state, why, model in rows:
                f.write(f"| {name} | {state} | {why} | {model} |\n")
            f.write("\n")
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
