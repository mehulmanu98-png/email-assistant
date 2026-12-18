from types import SimpleNamespace

import app.ai_enrichment as enrichment


class _QueryResult:
    def all(self):
        return []


class _Database:
    def __init__(self):
        self.queried = False

    def scalars(self, statement):
        self.queried = True
        return _QueryResult()


def test_external_provider_credentials_do_not_enable_private_email_without_consent(monkeypatch):
    monkeypatch.setattr(enrichment.settings, "gemini_api_key", "")
    monkeypatch.setattr(enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(enrichment.settings, "email_external_provider_fallback_enabled", False)
    monkeypatch.setattr(enrichment, "enabled_external_providers", lambda: ["groq", "cloudflare"])
    db = _Database()
    account = SimpleNamespace(id=1, user_id=2)

    result = enrichment.enrich_synced_messages(db, account)

    assert result == {
        "processed": 0,
        "failed": 0,
        "skipped": "No free AI provider is enabled and configured",
    }
    assert db.queried is False


def test_external_provider_preflight_is_available_after_explicit_consent(monkeypatch):
    monkeypatch.setattr(enrichment.settings, "gemini_api_key", "")
    monkeypatch.setattr(enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(enrichment.settings, "email_external_provider_fallback_enabled", True)
    monkeypatch.setattr(enrichment, "enabled_external_providers", lambda: ["groq"])
    db = _Database()
    account = SimpleNamespace(id=1, user_id=2)

    result = enrichment.enrich_synced_messages(db, account)

    assert result == {"processed": 0, "failed": 0, "remaining": 0}
    assert db.queried is True
