import pytest

from app import ai_enrichment


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code
        self.headers = {}
        self.is_error = status_code >= 400
        self.text = "provider diagnostic body must not be copied into logs"

    def json(self):
        return {"steps": []}


@pytest.fixture(autouse=True)
def reset_gemini_clock(monkeypatch):
    monkeypatch.setattr(ai_enrichment, "_last_gemini_request_at", 0.0)
    monkeypatch.setattr(ai_enrichment.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(ai_enrichment.time, "sleep", lambda _seconds: None)


def test_gemini_503_retries_are_bounded_then_stop_batch(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(ai_enrichment.httpx, "post", lambda *args, **kwargs: (calls.append(1) or FakeResponse(503)))

    with pytest.raises(ai_enrichment.GeminiBatchStop, match="HTTP 503"):
        ai_enrichment._gemini_text("synthetic test prompt")

    assert len(calls) == 3


def test_gemini_429_is_not_retried_and_stops_batch(monkeypatch):
    calls = []
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(ai_enrichment.httpx, "post", lambda *args, **kwargs: (calls.append(1) or FakeResponse(429)))

    with pytest.raises(ai_enrichment.GeminiBatchStop, match="HTTP 429"):
        ai_enrichment._gemini_text("synthetic test prompt")

    assert len(calls) == 1


def test_batch_stop_is_not_hidden_by_generic_fallback_error(monkeypatch):
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(ai_enrichment.settings, "email_external_provider_fallback_enabled", False)
    monkeypatch.setattr(
        ai_enrichment,
        "_gemini_text",
        lambda _prompt: (_ for _ in ()).throw(ai_enrichment.GeminiBatchStop("Gemini HTTP 503")),
    )

    with pytest.raises(ai_enrichment.GeminiBatchStop, match="HTTP 503"):
        ai_enrichment._generate_text("synthetic test prompt")
