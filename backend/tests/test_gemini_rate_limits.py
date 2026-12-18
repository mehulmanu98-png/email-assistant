import httpx
import pytest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import app.ai_enrichment as enrichment


URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def _response(status: int, *, headers=None, payload=None):
    return httpx.Response(
        status,
        headers=headers,
        json=payload or {},
        request=httpx.Request("POST", URL),
    )


def _configure(monkeypatch):
    monkeypatch.setattr(enrichment.settings, "gemini_api_key", "test-only-key")
    monkeypatch.setattr(enrichment.settings, "gemini_model", "gemini-3.8-flash")
    monkeypatch.setattr(enrichment, "_last_gemini_request_at", 0.0)


def test_gemini_429_retries_once_when_short_retry_after_is_explicit(monkeypatch):
    _configure(monkeypatch)
    sleeps = []
    responses = iter([
        _response(429, headers={"Retry-After": "2"}),
        _response(200, payload={"steps": [{
            "type": "model_output",
            "content": [{"type": "text", "text": "summary"}],
        }]}),
    ])
    monkeypatch.setattr(enrichment.httpx, "post", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr(enrichment.time, "sleep", sleeps.append)

    assert enrichment._gemini_text("test prompt") == "summary"
    assert sleeps == [enrichment.MIN_GEMINI_REQUEST_INTERVAL_SECONDS]


@pytest.mark.parametrize("headers", [{}, {"Retry-After": "120"}, {"Retry-After": "not-a-number"}])
def test_gemini_429_without_safe_short_retry_after_stops_batch(monkeypatch, headers):
    _configure(monkeypatch)
    calls = []
    monkeypatch.setattr(
        enrichment.httpx,
        "post",
        lambda *args, **kwargs: calls.append(1) or _response(429, headers=headers),
    )
    monkeypatch.setattr(enrichment.time, "sleep", lambda _: pytest.fail("must not sleep or retry"))

    with pytest.raises(enrichment.GeminiBatchStop, match="HTTP 429"):
        enrichment._gemini_text("test prompt")
    assert len(calls) == 1


def test_gemini_429_is_retried_at_most_once(monkeypatch):
    _configure(monkeypatch)
    calls = []
    monkeypatch.setattr(
        enrichment.httpx,
        "post",
        lambda *args, **kwargs: calls.append(1) or _response(429, headers={"Retry-After": "1"}),
    )
    monkeypatch.setattr(enrichment.time, "sleep", lambda _: None)

    with pytest.raises(enrichment.GeminiBatchStop, match="HTTP 429"):
        enrichment._gemini_text("test prompt")
    assert len(calls) == 2


def test_gemini_429_on_final_attempt_stops_batch_without_falling_through(monkeypatch):
    _configure(monkeypatch)
    responses = iter([
        _response(503),
        _response(503),
        _response(429, headers={"Retry-After": "1"}),
    ])
    monkeypatch.setattr(enrichment.httpx, "post", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr(enrichment.time, "sleep", lambda _: None)

    with pytest.raises(enrichment.GeminiBatchStop, match="HTTP 429"):
        enrichment._gemini_text("test prompt")


def test_retry_after_accepts_future_http_date_within_bound():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    header = format_datetime(now + timedelta(seconds=20), usegmt=True)

    assert enrichment._retry_after_seconds(header, now=now) == 20


def test_retry_after_rejects_expired_http_date():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    header = format_datetime(now - timedelta(seconds=1), usegmt=True)

    assert enrichment._retry_after_seconds(header, now=now) is None


@pytest.mark.parametrize("header", [
    "not-a-date",
    "Fri, 18 Dec 2026 12:00:20",  # HTTP-date must include its timezone.
    "Fri, 18 Dec 2026 12:00:31 GMT",
])
def test_retry_after_rejects_invalid_or_excessive_http_date(header):
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)

    assert enrichment._retry_after_seconds(header, now=now) is None


def test_gemini_http_error_does_not_expose_provider_response_body(monkeypatch):
    _configure(monkeypatch)
    marker = "private-provider-response-marker"
    response = httpx.Response(
        400,
        text=marker,
        request=httpx.Request("POST", URL),
    )
    monkeypatch.setattr(enrichment.httpx, "post", lambda *args, **kwargs: response)

    with pytest.raises(RuntimeError) as exc_info:
        enrichment._gemini_text("test prompt")

    assert "HTTP 400" in str(exc_info.value)
    assert marker not in str(exc_info.value)


@pytest.mark.parametrize("header", ["2.5", "+2", "-1", "1e1", "NaN", "Infinity"])
def test_retry_after_rejects_non_rfc_delta_seconds(header):
    assert enrichment._retry_after_seconds(header) is None


@pytest.mark.parametrize("header, expected", [("0", 0.0), ("2", 2.0), ("30", 30.0)])
def test_retry_after_accepts_integer_delta_seconds(header, expected):
    assert enrichment._retry_after_seconds(header) == expected
