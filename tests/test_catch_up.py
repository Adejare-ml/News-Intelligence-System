"""Catch-up runs after an outage: a wider freshness window and a per-run cap."""
from datetime import datetime, timedelta

import pytest

from backend.app.core.config import settings
from backend.app.services import ingestion
from run_pipeline import cap_new_candidates


@pytest.mark.parametrize("days,hours", [
    (None, 48), ("", 48), (0, 48), (-3, 48), ("abc", 48),
    (7, 168), ("19", 456), (90, 31 * 24), (0.01, 1), ("nan", 48), ("19d", 48), ("inf", 48),
])
def test_lookback_hours(monkeypatch, days, hours):
    monkeypatch.setattr(settings, "INGEST_LOOKBACK_DAYS", days, raising=False)
    assert ingestion.lookback_hours() == hours


def _item(url, hours_ago):
    when = (datetime.utcnow() - timedelta(hours=hours_ago)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    return {"url": url, "published_at": when}


def test_cap_keeps_everything_when_unset():
    items = [_item("a", 5), _item("b", 1)]
    assert cap_new_candidates(items, None) is items
    assert cap_new_candidates(items, "") is items
    assert cap_new_candidates(items, "0") is items
    assert cap_new_candidates(items, "junk") is items
    assert cap_new_candidates(items, "nan") is items
    assert cap_new_candidates(items, 5) is items


def test_cap_takes_the_newest():
    items = [_item("old", 300), _item("new", 1), _item("mid", 50), {"url": "undated"}]
    assert [i["url"] for i in cap_new_candidates(items, 2)] == ["new", "mid"]
    assert [i["url"] for i in cap_new_candidates(items, "2.0")] == ["new", "mid"]


def test_google_news_asks_for_the_whole_window(monkeypatch):
    seen = []

    class Resp:
        content = b"<rss><channel></channel></rss>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(ingestion, "http_get_with_retry", lambda url, **kw: seen.append(url) or Resp())
    monkeypatch.setattr(settings, "INGEST_LOOKBACK_DAYS", None, raising=False)
    ingestion.NewsIngestionService.fetch_google_news_rss("CAC")
    assert "when%3A" not in seen[-1]
    monkeypatch.setattr(settings, "INGEST_LOOKBACK_DAYS", 19, raising=False)
    ingestion.NewsIngestionService.fetch_google_news_rss("CAC")
    assert "when%3A19d" in seen[-1]


def test_guardian_asks_for_newest_from_window_start(monkeypatch):
    calls = []

    class Resp:
        status_code = 200

        def json(self):
            return {"response": {"results": []}}

    monkeypatch.setattr(settings, "GUARDIAN_API_KEY", "k", raising=False)
    monkeypatch.setattr(ingestion, "http_get_with_retry", lambda url, params=None, **kw: calls.append(params) or Resp())
    monkeypatch.setattr(settings, "INGEST_LOOKBACK_DAYS", None, raising=False)
    ingestion.NewsIngestionService.fetch_guardian_news()
    p = calls[-1]
    assert p["order-by"] == "newest" and p["page-size"] == 25
    assert p["from-date"] == (datetime.utcnow() - timedelta(hours=48)).date().isoformat()
    monkeypatch.setattr(settings, "INGEST_LOOKBACK_DAYS", 10, raising=False)
    ingestion.NewsIngestionService.fetch_guardian_news()
    p = calls[-1]
    assert p["page-size"] == 100
    assert p["from-date"] == (datetime.utcnow() - timedelta(days=10)).date().isoformat()


@pytest.mark.parametrize("value", ["", "7", "junk"])
def test_settings_load_with_blank_or_odd_form_values(monkeypatch, value):
    # Scheduled runs pass the blank workflow inputs as "".
    from backend.app.core.config import Settings
    monkeypatch.setenv("INGEST_LOOKBACK_DAYS", value)
    monkeypatch.setenv("MAX_NEW_ARTICLES", value)
    loaded = Settings()
    assert loaded.MAX_NEW_ARTICLES == value
