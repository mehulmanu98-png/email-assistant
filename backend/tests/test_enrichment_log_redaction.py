from datetime import datetime, timezone
from types import SimpleNamespace

import app.ai_enrichment as enrichment


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class _Database:
    def __init__(self, rows):
        self.rows = rows
        self.added = []

    def scalars(self, statement):
        return _Rows(self.rows)

    def rollback(self):
        pass

    def add(self, item):
        self.added.append(item)

    def commit(self):
        pass


def test_enrichment_failure_log_does_not_include_exception_message(monkeypatch, caplog):
    marker = "PRIVATE_PROVIDER_RESPONSE_SENTINEL"
    row = SimpleNamespace(
        id=42,
        has_attachments=False,
        attachment_summary="",
        current_summary="",
        sender="sender@example.test",
        recipients="recipient@example.test",
        received_at=datetime(2026, 12, 19, tzinfo=timezone.utc),
        subject="Test",
        body_text="Private email body",
    )
    db = _Database([row])
    account = SimpleNamespace(id=1, user_id=2)

    monkeypatch.setattr(enrichment.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(enrichment.settings, "email_external_provider_fallback_enabled", False)

    def fail_with_sensitive_message(prompt):
        raise RuntimeError(marker)

    monkeypatch.setattr(enrichment, "_generate_text", fail_with_sensitive_message)

    result = enrichment.enrich_synced_messages(db, account)

    assert result["failed"] == 1
    assert marker not in caplog.text
    assert "RuntimeError" in caplog.text
    assert len(db.added) == 1
