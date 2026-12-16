from app import ai_enrichment


def test_email_content_never_falls_back_without_separate_consent(monkeypatch):
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "configured-test-key")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(ai_enrichment.settings, "email_external_provider_fallback_enabled", False)
    monkeypatch.setattr(ai_enrichment, "_gemini_text", lambda prompt: (_ for _ in ()).throw(RuntimeError("Gemini HTTP 503")))
    monkeypatch.setattr(ai_enrichment, "enabled_external_providers", lambda: ["groq", "cloudflare"])

    def must_not_route(*args, **kwargs):
        raise AssertionError("Private email content must not be sent to another provider")

    monkeypatch.setattr(ai_enrichment, "generate_with_external_provider", must_not_route)
    try:
        ai_enrichment._generate_text("private email content")
    except RuntimeError as exc:
        assert "Explicit email-provider consent is required" in str(exc)
    else:
        raise AssertionError("Expected email-provider consent gate")


def test_email_external_fallback_requires_both_consent_and_provider_enablement(monkeypatch):
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "configured-test-key")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(ai_enrichment.settings, "email_external_provider_fallback_enabled", True)
    monkeypatch.setattr(ai_enrichment, "_gemini_text", lambda prompt: (_ for _ in ()).throw(RuntimeError("Gemini HTTP 503")))
    monkeypatch.setattr(ai_enrichment, "enabled_external_providers", lambda: ["groq"])
    monkeypatch.setattr(ai_enrichment, "generate_with_external_provider", lambda provider, prompt: "test summary")

    result, provider = ai_enrichment._generate_text("test email content")
    assert result == "test summary"
    assert provider == "groq"
