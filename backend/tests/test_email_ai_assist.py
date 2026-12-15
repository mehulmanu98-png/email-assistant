from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main
from app.schemas import EmailAIAssistIn


class FakeDB:
    def __init__(self, source, account):
        self.source = source
        self.account = account

    def scalar(self, _query):
        return self.source

    def get(self, model, _id):
        return self.account

    def commit(self):
        raise AssertionError("Draft generation must not send or persist a draft automatically.")

    def rollback(self):
        pass


def setup_ai(monkeypatch):
    monkeypatch.setattr(main.settings, "gemini_api_key", "test-key")
    source = SimpleNamespace(
        id=123, user_id=7, account_id=9, is_trashed=False,
        sender="sender@example.com", recipients="owner@example.com",
        received_at=None, subject="Question", body_text="Please confirm the meeting date.",
        current_summary="", thread_summary="",
    )
    account = SimpleNamespace(id=9, user_id=7, email="owner@example.com")
    db = FakeDB(source, account)
    monkeypatch.setattr(main, "load_provider_thread", lambda *_args: ([source], True, [], 1))
    return source, account, db


def test_ai_reply_returns_text_without_sending_or_persisting(monkeypatch):
    _source, _account, db = setup_ai(monkeypatch)

    class Response:
        status_code = 200
        def json(self):
            return {"steps": [{"type": "model_output", "content": [{"type": "text", "text": "Thank you. I will confirm shortly."}]}]}

    monkeypatch.setattr(main.httpx, "post", lambda *args, **kwargs: Response())
    user = SimpleNamespace(id=7)
    result = main.email_ai_assist(123, EmailAIAssistIn(mode="draft", instruction="Draft a reply"), user, db)
    assert result["text"] == "Thank you. I will confirm shortly."
    assert result["provider"] == "gemini"


def test_ai_reply_reports_missing_provider_key(monkeypatch):
    source, account, db = setup_ai(monkeypatch)
    monkeypatch.setattr(main.settings, "gemini_api_key", "")
    with pytest.raises(HTTPException) as exc:
        main.email_ai_assist(123, EmailAIAssistIn(mode="draft"), SimpleNamespace(id=7), db)
    assert exc.value.status_code == 503
    assert "api key is not configured" in exc.value.detail.lower()


@pytest.mark.parametrize(
    ("status", "expected_status", "message"),
    [
        (400, 502, "GEMINI_MODEL"),
        (403, 503, "API key"),
        (429, 503, "quota"),
        (503, 503, "temporarily unavailable"),
    ],
)
def test_ai_reply_exposes_safe_provider_error_class(monkeypatch, status, expected_status, message):
    _source, _account, db = setup_ai(monkeypatch)

    class Response:
        status_code = status
        def json(self):
            return {}

    monkeypatch.setattr(main.httpx, "post", lambda *args, **kwargs: Response())
    with pytest.raises(HTTPException) as exc:
        main.email_ai_assist(123, EmailAIAssistIn(mode="draft"), SimpleNamespace(id=7), db)
    assert exc.value.status_code == expected_status
    assert message.lower() in exc.value.detail.lower()
    assert "test-key" not in exc.value.detail
