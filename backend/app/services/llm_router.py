"""Which LLM providers can answer this run, and which task each one gets.

A configured provider is not an available one. On 2026-12-20 every run
failed the same way: the Claude key answered 401, Ollama answered 402 (no
included credit covered gemma4), NVIDIA answered 410 for a retired model,
and every article spent a request on each of them before the run gave up.

check() asks each configured provider once, at the start of a run, whether
it will answer: a free metadata call where that settles it, and a request
for a few tokens where only a real request tells (a key with no credit
passes every metadata call). Where the provider lists its live models, it
also picks the model: NVIDIA's first preferred model that is still live,
Ollama's first model that the account's included credit actually covers.

A provider is taken out only on a definite no: a rejected key (401/403),
no credit (402), no live model. A timeout or an unexpected error leaves it
in, and the cascade copes with it as before. During the run, note_failure()
takes a provider out as soon as it answers 401, 402 or 403, so the rest of
the run stops spending a request per article on it.

TASK_ORDER says who does what. Claude leads every task, NVIDIA (free with a
key) comes second, and Ollama comes last everywhere: Ollama Cloud's free
allowance is small, so it answers only when everything ahead of it fails.

Nothing here logs an exception's text or a key: status codes and exception
class names only.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

PROVIDERS = ("claude", "gemini", "nvidia", "ollama", "openai")
NAMES = {"claude": "Claude", "gemini": "Gemini", "nvidia": "NVIDIA", "ollama": "Ollama", "openai": "OpenAI"}

TASK_ORDER: Dict[str, Tuple[str, ...]] = {
    "extract": ("claude", "nvidia", "ollama"),
    "report": ("claude", "nvidia", "gemini", "openai", "ollama"),
    "digest": ("claude", "nvidia", "gemini", "openai", "ollama"),
}
TASK_NAMES = {"extract": "article extraction", "report": "daily brief", "digest": "email overview"}

# Each probe request gets this long; the whole check gets CHECK_BUDGET.
PROBE_TIMEOUT = 15.0
CHECK_BUDGET = 60.0
# Answers that mean "this provider will not work this run, whatever we send".
FATAL_STATUSES = (401, 402, 403)
# Ollama models tried before giving up: the configured one, then the
# smallest models Ollama Cloud lists, which are the ones a free allowance
# is most likely to cover.
MAX_OLLAMA_TRIES = 4
PROBE_PROMPT = [{"role": "user", "content": "Reply with the word OK."}]

Result = Tuple[bool, str, Optional[str]]


@dataclass
class ProviderStatus:
    name: str
    configured: bool
    available: bool
    detail: str = ""
    model: Optional[str] = None


_status: Dict[str, ProviderStatus] = {}
_checked_at: Optional[str] = None


def reset() -> None:
    global _checked_at
    _status.clear()
    _checked_at = None


def checked() -> bool:
    return _checked_at is not None


def usable(name: str) -> bool:
    """False only when this run's check, or a failure since, ruled it out.
    A provider that was not configured when the check ran was not judged."""
    status = _status.get(name)
    return status is None or not status.configured or status.available


def model(name: str) -> Optional[str]:
    """The model the check chose for this provider, if it chose one."""
    status = _status.get(name)
    return status.model if status and status.available else None


def status_of(exc: BaseException) -> Optional[int]:
    """The HTTP status an SDK error carries, whichever SDK raised it."""
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and 100 <= value < 600:
            return value
    value = getattr(getattr(exc, "response", None), "status_code", None)
    return value if isinstance(value, int) else None


def note_failure(name: str, exc: BaseException) -> None:
    """Take a provider out for the rest of the run when an answer says it is
    unusable (bad key, no credit). Only after check() has run, so a test or a
    one-off script never inherits one call's failure."""
    status = status_of(exc)
    if not checked() or status not in FATAL_STATUSES:
        return
    current = _status.get(name)
    if current is None or not current.available:
        return
    current.available = False
    current.detail = f"answered {status} during the run"
    logger.warning(f"{NAMES.get(name, name)} answered {status}; skipping it for the rest of this run.")


def order(task: str, configured: Dict[str, bool]) -> List[str]:
    """The providers that will be tried for a task, in order."""
    return [p for p in TASK_ORDER[task] if configured.get(p) and usable(p)]


def check(configured: Dict[str, bool], probes: Optional[Dict[str, Callable[[], Result]]] = None,
          budget: float = CHECK_BUDGET) -> Dict[str, ProviderStatus]:
    """Probe every configured provider, in parallel, within `budget` seconds."""
    global _checked_at
    reset()
    probes = PROBES if probes is None else probes
    results: Dict[str, ProviderStatus] = {}
    todo = {p: probes[p] for p in PROVIDERS if configured.get(p) and p in probes}
    pool = ThreadPoolExecutor(max_workers=max(1, len(todo)))
    try:
        futures = {p: pool.submit(_safe, p, fn) for p, fn in todo.items()}
        deadline = time.monotonic() + budget
        for p, future in futures.items():
            try:
                available, detail, chosen = future.result(timeout=max(0.0, deadline - time.monotonic()))
            except FuturesTimeout:
                available, detail, chosen = True, "check timed out; will still be tried", None
            results[p] = ProviderStatus(p, True, available, detail, chosen)
    finally:
        # Do not wait for a probe stuck past the budget; each request has its
        # own timeout and the thread ends with it.
        pool.shutdown(wait=False, cancel_futures=True)
    for p in PROVIDERS:
        if p not in results:
            on = bool(configured.get(p))
            results[p] = ProviderStatus(p, on, on, "no check; will be tried" if on else "not configured")
    _status.update(results)
    _checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return dict(_status)


def _safe(name: str, probe: Callable[[], Result]) -> Result:
    try:
        return probe()
    except Exception as exc:
        status = status_of(exc)
        if status in (401, 403):
            return False, f"key rejected ({status})", None
        if status == 402:
            return False, "no credit (402)", None
        why = f"HTTP {status}" if status else type(exc).__name__
        return True, f"check inconclusive ({why}); will still be tried", None


def describe(configured: Dict[str, bool]) -> str:
    """One line for logs and error messages: each configured provider and why."""
    parts = []
    for p in PROVIDERS:
        if not configured.get(p):
            continue
        s = _status.get(p)
        parts.append(f"{NAMES[p]}: {s.detail}" if s else f"{NAMES[p]}: not checked")
    return "; ".join(parts) or "no provider configured"


def log_summary(configured: Dict[str, bool]) -> List[str]:
    lines = []
    for p in PROVIDERS:
        s = _status.get(p)
        if not s or not s.configured:
            continue
        state = "ready" if s.available else "skipped"
        lines.append(f"LLM check: {NAMES[p]:<7} {state:<7} {s.detail}" + (f" [model {s.model}]" if s.model else ""))
    for task, label in TASK_NAMES.items():
        chain = ", ".join(NAMES[p] for p in order(task, configured)) or "none"
        lines.append(f"LLM routing: {label} -> {chain}")
    for line in lines:
        logger.info(line)
    return lines


def as_dict(configured: Dict[str, bool]) -> Dict[str, Any]:
    """What the site shows: no keys, no exception text, only our own words."""
    return {
        "checked_at": _checked_at,
        "providers": [asdict(_status[p]) for p in PROVIDERS if p in _status],
        "tasks": {task: order(task, configured) for task in TASK_ORDER},
    }


# --- probes -------------------------------------------------------------------------------

def try_models(candidates: Iterable[str], attempt: Callable[[str], Any]) -> Result:
    """The first model that answers. 402/404/410/429 move on to the next
    candidate; a rejected key ends the search, since every model would
    reject it the same way."""
    refused = []
    for name in candidates:
        try:
            attempt(name)
            return True, "answered", name
        except Exception as exc:
            status = status_of(exc)
            if status in (401, 403):
                return False, f"key rejected ({status})", None
            if status in (402, 404, 410, 429):
                refused.append(f"{name} {status}")
                continue
            raise
    if not refused:
        return False, "no model to try", None
    if all(r.endswith(" 402") for r in refused):
        return False, "no included or purchased credit covers " + ", ".join(r[:-4] for r in refused), None
    return False, "no model answered (" + ", ".join(refused) + ")", None


def pick_live(preferences: Iterable[str], live: Iterable[str]) -> List[str]:
    """Preferred models that the provider still lists, in preference order."""
    live = set(live)
    seen: List[str] = []
    for name in preferences:
        name = (name or "").strip()
        if name and name in live and name not in seen:
            seen.append(name)
    return seen


def ollama_allowance(data: Any) -> Tuple[Optional[bool], str]:
    """(has credit, note) from GET /api/balance. None when the shape is unknown.

    Current plans answer included/purchased balances in dollars; legacy
    plans answer a remaining_percent per usage window."""
    if not isinstance(data, dict):
        return None, ""
    total = None
    for part in ("included", "purchased"):
        value = data.get(part, {}).get("balance_usd") if isinstance(data.get(part), dict) else None
        if isinstance(value, (int, float)):
            total = (total or 0.0) + float(value)
    if total is not None:
        return total > 0, f"${total:.2f} credit left"

    percents: List[float] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            value = node.get("remaining_percent")
            if isinstance(value, (int, float)):
                percents.append(float(value))
            for child in node.values():
                walk(child)

    walk(data)
    if percents:
        low = min(percents)
        return low > 0, f"{low:.0f}% of the usage window left"
    return None, ""


def ollama_candidates(configured_model: str, extra: Iterable[str], listed: List[Dict[str, Any]],
                      cloud: bool, limit: int = MAX_OLLAMA_TRIES) -> List[str]:
    names: List[str] = []

    def add(name: Optional[str]) -> None:
        name = (name or "").strip()
        if name and name not in names:
            names.append(name)

    configured_model = (configured_model or "").strip()
    # The direct API at ollama.com names models as /api/tags lists them
    # (gemma4:31b); the "-cloud" form is what the local app pulls.
    if cloud and configured_model.endswith("-cloud"):
        add(configured_model[: -len("-cloud")])
    add(configured_model)
    for name in extra:
        add(name)
    usable_models = [m for m in listed if isinstance(m, dict) and m.get("name")
                     and "completion" in (m.get("capabilities") or ["completion"])]
    sized = sorted((m for m in usable_models if (m.get("size") or 0) > 0), key=lambda m: m["size"])
    for m in sized:
        if len(names) >= limit:
            break
        add(m["name"])
    if not cloud and not names[1:] and usable_models:
        add(usable_models[0]["name"])
    return names[:limit]


def is_ollama_cloud(url: str) -> bool:
    """True for ollama.com itself, by host name: a substring test would also
    match a host like ollama.com.example.net, and send it the cloud key."""
    from urllib.parse import urlparse

    host = (urlparse(url if "://" in url else f"https://{url}").hostname or "").lower()
    return host == "ollama.com" or host.endswith(".ollama.com")


def _get_json(url: str, headers: Dict[str, str]) -> Tuple[Optional[int], Any]:
    import requests

    try:
        response = requests.get(url, headers=headers, timeout=PROBE_TIMEOUT)
    except requests.RequestException as exc:
        logger.info(f"LLM check: GET {url.split('?')[0]} failed ({type(exc).__name__}).")
        return None, None
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, None


def probe_claude() -> Result:
    import anthropic
    from backend.app.services import claude_llm

    client = anthropic.Anthropic(api_key=(settings.ANTHROPIC_API_KEY or "").strip(),
                                 timeout=PROBE_TIMEOUT, max_retries=0)
    extract = (settings.ANTHROPIC_EXTRACT_MODEL or "").strip() or claude_llm.DEFAULT_EXTRACT_MODEL
    writing = (settings.ANTHROPIC_WRITING_MODEL or "").strip() or claude_llm.DEFAULT_WRITING_MODEL
    try:
        # A real request, a few tokens on the small model: the only check
        # that also proves the account has credit.
        client.messages.create(model=extract, max_tokens=16, messages=PROBE_PROMPT)
        if writing != extract:
            client.models.retrieve(writing)
    except anthropic.AuthenticationError:
        return False, "key rejected (401)", None
    except anthropic.PermissionDeniedError:
        return False, "key not allowed (403)", None
    except anthropic.NotFoundError:
        return False, "a configured Claude model is not available to this key (404)", None
    return True, "answered", extract


def probe_gemini() -> Result:
    import google.generativeai as genai
    from backend.app.services import llm

    name = (settings.GEMINI_MODEL or "").strip() or llm.DEFAULT_GEMINI_MODEL
    genai.configure(api_key=(settings.GEMINI_API_KEY or "").strip())
    try:
        # Model metadata: free, and it fails on a bad key or an unknown model.
        genai.get_model(name if name.startswith("models/") else f"models/{name}",
                        request_options={"timeout": PROBE_TIMEOUT})
    except Exception as exc:
        status = status_of(exc)
        if status in (400, 401, 403):
            # Google answers an invalid key with 400 INVALID_ARGUMENT.
            return False, f"key rejected ({status})", None
        if status == 404:
            return False, f"model {name} not found (404)", None
        raise
    return True, "key accepted", name


def probe_nvidia() -> Result:
    from openai import OpenAI
    from backend.app.services import llm

    client = OpenAI(base_url=llm.NVIDIA_BASE_URL, api_key=(settings.NVIDIA_API_KEY or "").strip(),
                    timeout=PROBE_TIMEOUT, max_retries=0)
    preferences = [settings.NVIDIA_MODEL, llm.DEFAULT_NVIDIA_MODEL,
                   settings.NVIDIA_MODEL_FALLBACK, llm.DEFAULT_NVIDIA_MODEL_FALLBACK]
    live = [m.id for m in client.models.list()]
    candidates = pick_live(preferences, live)
    if not candidates:
        return False, "none of the preferred models is live; set NVIDIA_MODEL to one from /v1/models", None

    def attempt(name: str) -> None:
        client.chat.completions.create(model=name, messages=PROBE_PROMPT, max_tokens=8)

    return try_models(candidates, attempt)


def probe_ollama() -> Result:
    from openai import OpenAI
    from backend.app.services import llm

    host = ((settings.OLLAMA_HOST or "").strip() or llm.OLLAMA_CLOUD_HOST).rstrip("/")
    root = host[:-3] if host.endswith("/v1") else host
    key = (settings.OLLAMA_API_KEY or "").strip()
    cloud = is_ollama_cloud(root)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    notes: List[str] = []
    if cloud:
        if not key:
            return False, "Ollama Cloud needs OLLAMA_API_KEY", None
        status, data = _get_json(f"{root}/api/balance", headers)
        if status in (401, 403):
            return False, f"key rejected ({status})", None
        if status == 200:
            has_credit, note = ollama_allowance(data)
            if has_credit is False:
                return False, f"no credit left this period ({note}); the free allowance resets monthly", None
            if note:
                notes.append(note)
    status, data = _get_json(f"{root}/api/tags", headers)
    listed = data.get("models", []) if status == 200 and isinstance(data, dict) else []
    extra = [m for m in (settings.OLLAMA_MODEL_CANDIDATES or "").split(",") if m.strip()]
    candidates = ollama_candidates(llm.LLMService._ollama_model(configured_only=True), extra, listed, cloud)
    client = OpenAI(base_url=f"{root}/v1", api_key=key or "ollama", timeout=PROBE_TIMEOUT, max_retries=0)

    def attempt(name: str) -> None:
        client.chat.completions.create(model=name, messages=PROBE_PROMPT, max_tokens=8)

    available, detail, chosen = try_models(candidates, attempt)
    return available, "; ".join([detail] + notes), chosen


def probe_openai() -> Result:
    from openai import OpenAI
    from backend.app.services import llm

    client = OpenAI(api_key=(settings.OPENAI_API_KEY or "").strip(), timeout=PROBE_TIMEOUT, max_retries=0)
    try:
        client.models.retrieve(llm.DEFAULT_OPENAI_MODEL)
    except Exception as exc:
        if status_of(exc) == 404:
            return False, f"model {llm.DEFAULT_OPENAI_MODEL} not available to this key (404)", None
        raise
    return True, "key accepted", llm.DEFAULT_OPENAI_MODEL


PROBES: Dict[str, Callable[[], Result]] = {
    "claude": probe_claude,
    "gemini": probe_gemini,
    "nvidia": probe_nvidia,
    "ollama": probe_ollama,
    "openai": probe_openai,
}
