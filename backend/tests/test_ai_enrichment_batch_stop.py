from datetime import datetime, timezone
from types import SimpleNamespace

from app import ai_enrichment


class FakeRows:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, rows):
        self.rows = rows
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    def scalars(self, _statement):
        return FakeRows(self.rows)

    def add(self, item):
        self.added.append(item)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def make_message(message_id):
    return SimpleNamespace(
        id=message_id,
        sender="sender@example.test",
        recipients="recipient@example.test",
        received_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
        subject=f"Synthetic message {message_id}",
        body_text="Synthetic test content only.",
        has_attachments=False,
        current_summary="",
        attachment_summary="",
    )


def test_enrichment_loop_stops_after_provider_wide_gemini_failure(monkeypatch):
    account = SimpleNamespace(id=7, user_id=11, provider="icloud")
    db = FakeDB([make_message(101), make_message(102), make_message(103)])
    attempted = []

    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "synthetic-test-key")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(ai_enrichment, "enabled_external_providers", lambda: [])
    monkeypatch.setattr(
        ai_enrichment,
        "_generate_text",
        lambda _prompt: (
            attempted.append("called")
            or (_ for _ in ()).throw(ai_enrichment.GeminiBatchStop("synthetic HTTP 503"))
        ),
    )

    result = ai_enrichment.enrich_synced_messages(db, account, batch_size=3)

    assert attempted == ["called"]
    assert result == {"processed": 0, "failed": 1, "remaining": 2}
    assert db.rollbacks == 1
    assert db.commits == 1
    assert len(db.added) == 1
    assert db.added[0].category == "ai_enrichment"
    assert db.added[0].severity == "error"
    assert "101" in db.added[0].message
    assert "synthetic" not in db.added[0].message
