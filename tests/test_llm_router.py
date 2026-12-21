"""The LLM provider check: who answers this run, and who does what."""
import time

import pytest

from backend.app.core.config import settings
from backend.app.services import claude_llm, llm_router
from backend.app.services.llm import LLMCascadeError, LLMService


class StatusError(Exception):
    """Stands in for an SDK error: they all carry the HTTP status."""

    def __init__(self, status):
        super().__init__(f"HTTP {status} with a body that must never be logged")
        self.status_code = status


@pytest.fixture
def keys(monkeypatch):
    """Claude, NVIDIA and Ollama configured; Gemini and OpenAI not."""
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setattr(settings, "NVIDIA_API_KEY", "nv-test")
    monkeypatch.setattr(settings, "OLLAMA_API_KEY", "ol-test")
    monkeypatch.setattr(settings, "OLLAMA_HOST", None)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "ALLOW_HEURISTIC_FALLBACK", False)


def run_check(results):
    probes = {name: (lambda r=r: r) for name, r in results.items()}
    return llm_router.check(LLMService.configured_providers(), probes=probes)


# --- the check ----------------------------------------------------------------------------

def test_unconfigured_providers_are_not_probed(keys):
    called = []
    probes = {p: (lambda p=p: called.append(p) or (True, "answered", None)) for p in llm_router.PROVIDERS}
    status = llm_router.check(LLMService.configured_providers(), probes=probes)
    assert sorted(called) == ["claude", "nvidia", "ollama"]
    assert status["gemini"].detail == "not configured" and not status["gemini"].available


def test_a_rejected_key_takes_the_provider_out_of_every_task(keys):
    run_check({"claude": (False, "key rejected (401)", None),
               "nvidia": (True, "answered", "qwen/live"),
               "ollama": (True, "answered", "gpt-oss:20b")})
    assert LLMService.providers_for("extract") == ["nvidia", "ollama"]
    assert LLMService.providers_for("digest") == ["nvidia", "ollama"]
    assert "Claude: key rejected (401)" in LLMService.provider_report()


def test_ollama_comes_last_everywhere():
    for task, chain in llm_router.TASK_ORDER.items():
        assert chain[0] == "claude", task
        assert chain[1] == "nvidia", task
        assert chain[-1] == "ollama", task


def test_a_probe_error_with_a_bad_key_status_is_a_definite_no(keys):
    def rejected():
        raise StatusError(401)

    def broken():
        raise StatusError(500)

    status = llm_router.check(LLMService.configured_providers(),
                              probes={"claude": rejected, "nvidia": broken, "ollama": lambda: (True, "answered", None)})
    assert not status["claude"].available and status["claude"].detail == "key rejected (401)"
    # Anything short of a definite no keeps the provider in: the cascade copes.
    assert status["nvidia"].available and "HTTP 500" in status["nvidia"].detail
    assert "never be logged" not in status["nvidia"].detail


def test_a_slow_probe_does_not_hold_the_run(keys):
    def slow():
        time.sleep(2)
        return False, "late", None

    started = time.monotonic()
    status = llm_router.check(LLMService.configured_providers(), budget=0.2,
                              probes={"claude": slow, "nvidia": lambda: (True, "answered", None),
                                      "ollama": lambda: (True, "answered", None)})
    assert time.monotonic() - started < 1.5
    assert status["claude"].available and "timed out" in status["claude"].detail


def test_without_a_check_everything_configured_is_tried(keys):
    assert not llm_router.checked()
    assert LLMService.providers_for("extract") == ["claude", "nvidia", "ollama"]


# --- failures during the run --------------------------------------------------------------

def test_a_401_mid_run_takes_the_provider_out(keys):
    run_check({"claude": (True, "answered", None), "nvidia": (True, "answered", None),
               "ollama": (True, "answered", None)})
    llm_router.note_failure("nvidia", StatusError(500))
    assert llm_router.usable("nvidia")
    llm_router.note_failure("claude", StatusError(401))
    assert not llm_router.usable("claude")
    assert llm_router.status_of(StatusError(402)) == 402


def test_failures_before_any_check_change_nothing(keys):
    llm_router.note_failure("claude", StatusError(401))
    assert llm_router.usable("claude")


def test_claude_is_not_called_once_ruled_out(keys, monkeypatch):
    calls = []

    class Client:
        class messages:
            @staticmethod
            def create(**kwargs):
                calls.append(kwargs)
                raise StatusError(401)

    monkeypatch.setattr(claude_llm, "_client", Client())
    run_check({"claude": (True, "answered", None), "nvidia": (True, "answered", None),
               "ollama": (True, "answered", None)})
    assert claude_llm.extract("system", "user") == ""
    assert claude_llm.extract("system", "user") == ""
    assert len(calls) == 1


# --- the cascade uses the check -----------------------------------------------------------

def test_extraction_skips_a_ruled_out_provider_and_uses_the_live_model(keys, monkeypatch):
    run_check({"claude": (False, "key rejected (401)", None),
               "nvidia": (True, "answered", "vendor/live-model"),
               "ollama": (True, "answered", None)})
    tried = []
    monkeypatch.setattr(LLMService, "_run_claude", classmethod(lambda cls, t, x: tried.append("claude")))

    def nvidia(cls, title, text):
        tried.append(("nvidia", cls._nvidia_models()[0]))
        return {"relevant": True}

    monkeypatch.setattr(LLMService, "_run_nvidia", classmethod(nvidia))
    result = LLMService.analyze_article("Headline", "Body")
    assert result["engine"] == "nvidia"
    assert tried == [("nvidia", "vendor/live-model")]


def test_the_cascade_error_says_why_each_provider_was_skipped(keys):
    run_check({"claude": (False, "key rejected (401)", None),
               "nvidia": (False, "none of the preferred models is live", None),
               "ollama": (False, "no included or purchased credit covers gemma4:31b", None)})
    assert LLMService.extraction_ruled_out()
    with pytest.raises(LLMCascadeError) as err:
        LLMService.analyze_article("Headline", "Body")
    assert "key rejected (401)" in str(err.value) and "credit" in str(err.value)


def test_extraction_is_not_ruled_out_while_one_provider_answers(keys):
    run_check({"claude": (False, "key rejected (401)", None), "nvidia": (True, "answered", None),
               "ollama": (False, "no credit (402)", None)})
    assert not LLMService.extraction_ruled_out()


def test_the_ollama_model_follows_the_check(keys, monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_MODEL", None)
    assert LLMService._ollama_model() == "gemma4:31b-cloud"
    run_check({"claude": (True, "answered", None), "nvidia": (True, "answered", None),
               "ollama": (True, "answered", "gpt-oss:20b")})
    assert LLMService._ollama_model() == "gpt-oss:20b"
    assert LLMService._ollama_model(configured_only=True) == "gemma4:31b-cloud"


# --- choosing models ------------------------------------------------------------------------

def test_the_first_model_that_answers_is_chosen():
    def attempt(name):
        if name != "small":
            raise StatusError(402)

    assert llm_router.try_models(["big", "small", "other"], attempt) == (True, "answered", "small")


def test_no_credit_on_every_model_says_so():
    def attempt(name):
        raise StatusError(402)

    ok, detail, chosen = llm_router.try_models(["a", "b"], attempt)
    assert not ok and chosen is None
    assert detail == "no included or purchased credit covers a, b"


def test_a_rejected_key_stops_the_model_search():
    tried = []

    def attempt(name):
        tried.append(name)
        raise StatusError(401)

    assert llm_router.try_models(["a", "b"], attempt)[1] == "key rejected (401)"
    assert tried == ["a"]


def test_retired_models_are_passed_over():
    assert llm_router.pick_live(["", "gone/model", "live/one", "live/two", "live/one"],
                                ["live/one", "live/two", "other"]) == ["live/one", "live/two"]


@pytest.mark.parametrize("data, expected", [
    ({"included": {"balance_usd": 0.42, "allowance_usd": 1.0}, "purchased": {"balance_usd": 0}}, True),
    ({"included": {"balance_usd": 0, "allowance_usd": 1.0}, "purchased": {"balance_usd": 0}}, False),
    ({"session": {"remaining_percent": 0}, "weekly": {"remaining_percent": 40}}, False),
    ({"session": {"remaining_percent": 80}, "weekly": {"remaining_percent": 40}}, True),
    ({"something": "else"}, None),
    (None, None),
])
def test_the_ollama_balance_is_read(data, expected):
    assert llm_router.ollama_allowance(data)[0] is expected


def test_ollama_candidates_try_the_direct_name_then_the_smallest_models():
    listed = [
        {"name": "huge", "size": 900, "capabilities": ["completion"]},
        {"name": "tiny", "size": 10, "capabilities": ["completion", "tools"]},
        {"name": "unsized", "size": 0, "capabilities": ["completion"]},
        {"name": "classifier", "size": 5, "capabilities": ["decision"]},
        {"name": "small", "size": 50, "capabilities": ["completion"]},
    ]
    names = llm_router.ollama_candidates("gemma4:31b-cloud", ["mine"], listed, cloud=True)
    assert names == ["gemma4:31b", "gemma4:31b-cloud", "mine", "tiny"]
    assert llm_router.ollama_candidates("m", [], listed, cloud=True) == ["m", "tiny", "small", "huge"]


@pytest.mark.parametrize("url, expected", [
    ("https://ollama.com", True),
    ("https://api.ollama.com/v1", True),
    ("ollama.com", True),
    ("http://localhost:11434", False),
    ("https://ollama.com.example.net", False),
    ("https://example.net/ollama.com", False),
])
def test_only_ollama_com_itself_counts_as_the_cloud(url, expected):
    assert llm_router.is_ollama_cloud(url) is expected


def test_the_ollama_probe_finds_a_model_the_free_credit_covers(keys, monkeypatch):
    import openai

    pages = {
        "https://ollama.com/api/balance": (200, {"included": {"balance_usd": 0.3}, "purchased": {"balance_usd": 0}}),
        "https://ollama.com/api/tags": (200, {"models": [{"name": "gpt-oss:20b", "size": 13,
                                                          "capabilities": ["completion"]}]}),
    }
    monkeypatch.setattr(llm_router, "_get_json", lambda url, headers: pages[url])
    tried = []

    class FakeOpenAI:
        def __init__(self, **kwargs):
            assert kwargs["base_url"] == "https://ollama.com/v1"

            class Completions:
                @staticmethod
                def create(model, **kwargs):
                    tried.append(model)
                    if model != "gpt-oss:20b":
                        raise StatusError(402)

            self.chat = type("Chat", (), {"completions": Completions})()

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(settings, "OLLAMA_MODEL", None)
    monkeypatch.setattr(settings, "OLLAMA_MODEL_CANDIDATES", None)
    ok, detail, chosen = llm_router.probe_ollama()
    assert ok and chosen == "gpt-oss:20b"
    assert tried == ["gemma4:31b", "gemma4:31b-cloud", "gpt-oss:20b"]
    assert "$0.30 credit left" in detail


def test_the_ollama_probe_stops_at_an_empty_balance(keys, monkeypatch):
    monkeypatch.setattr(llm_router, "_get_json", lambda url, headers: (
        200, {"included": {"balance_usd": 0}, "purchased": {"balance_usd": 0}}))
    ok, detail, chosen = llm_router.probe_ollama()
    assert not ok and "resets monthly" in detail


# --- the run ----------------------------------------------------------------------------------

def test_a_run_that_cannot_extract_stops_before_the_first_article(keys, tmp_path, monkeypatch):
    import run_pipeline as rp
    from backend.app.db.excel_db import SheetsDatabase
    from backend.app.services.ingestion import NewsIngestionService

    d = SheetsDatabase()
    d.use_local = True
    d.local_path = str(tmp_path / "run.xlsx")
    d._cache = {}
    d._init_db()
    monkeypatch.setattr(rp, "db", d)
    monkeypatch.setattr(rp, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(NewsIngestionService, "collect_all", classmethod(lambda cls: [
        {"title": "A story", "source": "Punch", "url": "https://story.invalid/1", "raw_text": "Body"}]))
    monkeypatch.setattr(LLMService, "check_providers", classmethod(lambda cls: (
        run_check({"claude": (False, "key rejected (401)", None),
                   "nvidia": (False, "none of the preferred models is live", None),
                   "ollama": (False, "no credit (402)", None)})
        and llm_router.as_dict(cls.configured_providers()))))
    analysed = []
    monkeypatch.setattr(LLMService, "analyze_article", classmethod(lambda cls, t, x: analysed.append(t)))
    with pytest.raises(LLMCascadeError) as err:
        rp.run_pipeline()
    assert analysed == []
    assert "No LLM provider can extract" in str(err.value) and "key rejected (401)" in str(err.value)
    assert (tmp_path / "llm_providers.json").exists()


def test_settings_strip_whitespace_from_keys(monkeypatch):
    # The Guardian secret was saved with a leading space and got 401 for weeks.
    from backend.app.core.config import Settings
    monkeypatch.setenv("GUARDIAN_API_KEY", "  abc123\n")
    assert Settings().GUARDIAN_API_KEY == "abc123"


def test_alert_email_skips_without_smtp(monkeypatch, capsys):
    import importlib.util, pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "send_alert_email.py"
    spec = importlib.util.spec_from_file_location("send_alert_email", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("SMTP_USERNAME", "SMTP_PASSWORD", "MAIL_TO"):
        monkeypatch.delenv(name, raising=False)
    assert mod.main() == 0
    assert "skipping" in capsys.readouterr().out
    subject, body = mod.compose("failure", "https://run", "", "Claude: key rejected (401)")
    assert "failed" in subject and "key rejected" in body and "https://run" in body


@pytest.mark.parametrize("raw,expect", [
    ("sk-ant-api03-" + "a" * 95, "Console API key"),
    ("sk-ant-oat01-" + "a" * 95, "subscription login token"),
    ("sk-ant-admin01-" + "a" * 90, "Admin key"),
    ('"sk-ant-api03-abc"', "quote"),
    ("ANTHROPIC_API_KEY=sk-ant-api03-abc", "NAME="),
    ("", "not set"),
])
def test_describe_anthropic_key_never_shows_the_key(raw, expect):
    import importlib.util, pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "check_keys.py"
    spec = importlib.util.spec_from_file_location("check_keys", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = mod.describe_anthropic_key(raw)
    assert expect in text
    if raw:
        assert raw.strip() not in text and "a" * 20 not in text
