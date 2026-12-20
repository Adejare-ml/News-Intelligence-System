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


OTHER_PREFIXES = (
    ("nvapi-", "an NVIDIA key"), ("AIza", "a Gemini key"), ("sk-proj-", "an OpenAI key"),
    ("sk-", "an OpenAI-style key"), ("eyJ", "a login token (JWT), not an API key"),
    ("ghp_", "a GitHub token"), ("github_pat_", "a GitHub token"),
)


def bearer_works(raw: str) -> str:
    """Whether the value works as a login token (Authorization: Bearer)."""
    key = (raw or "").strip()
    if not key or key.startswith("sk-ant-api"):
        return ""
    saved = os.environ.pop("ANTHROPIC_API_KEY", None)  # else the SDK sends it too
    try:
        import anthropic

        anthropic.Anthropic(auth_token=key, timeout=15, max_retries=0).models.list(limit=1)
        return "it works as a login token, not as an API key"
    except Exception as exc:  # status only, never the text
        return f"not as a login token either ({getattr(exc, 'status_code', type(exc).__name__)})"
    finally:
        if saved is not None:
            os.environ["ANTHROPIC_API_KEY"] = saved


def describe_anthropic_key(raw: str) -> str:
    """What kind of value the Claude secret holds, never the value itself.

    A 401 on a key that works elsewhere usually means GitHub holds something
    else: a Claude subscription token, an admin key, quotes, or a "NAME="
    prefix. The fingerprint is the first 8 hex digits of the key's SHA-256,
    so it can be compared with a known-good copy without showing either.
    """
    import hashlib

    key = (raw or "").strip()
    if not key:
        return "not set"
    if key.startswith("sk-ant-api"):
        kind = "Console API key (the right kind)"
    elif key.startswith("sk-ant-oat"):
        kind = "Claude subscription login token, not an API key: the API rejects it"
    elif key.startswith("sk-ant-admin"):
        kind = "Admin key: it manages the account and cannot call models"
    elif key[:1] in "\"'":
        kind = "starts with a quote mark: paste the key without quotes"
    elif "=" in key[:40]:
        kind = "starts with NAME=: paste only the part after ="
    else:
        kind = "does not look like an Anthropic key (should start sk-ant-api)"
        other = next((label for prefix, label in OTHER_PREFIXES if key.startswith(prefix)), "")
        if other:
            kind += f"; it starts like {other}"
    notes = []
    at = key.find("sk-ant-")
    if at > 0:
        notes.append(f"an Anthropic key starts {at} characters in, so something is pasted before it")
    odd = sorted({c for c in key if not (c.isalnum() or c in "-_")})
    if odd:
        notes.append("contains " + " ".join(repr(c) for c in odd))
    if any(c.isspace() for c in key):
        notes.append("has a space or line break inside")
    fingerprint = hashlib.sha256(key.encode()).hexdigest()[:8]
    return f"{kind}; {len(key)} characters; fingerprint {fingerprint}" + (f"; {', '.join(notes)}" if notes else "")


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
    shape = describe_anthropic_key(settings.ANTHROPIC_API_KEY or "")
    bearer = bearer_works(settings.ANTHROPIC_API_KEY or "")
    if bearer:
        shape += f"; {bearer}"
    print(f"Claude secret holds: {shape}")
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
            f.write(f"\nClaude secret holds: {shape}\n\n")
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
