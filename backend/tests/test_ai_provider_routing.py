from app import ai_enrichment


def test_gemini_falls_back_to_groq(monkeypatch):
    monkeypatch.setattr(ai_enrichment.settings, "email_external_provider_fallback_enabled", True)
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "gemini-key")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", True)
    monkeypatch.setattr(ai_enrichment, "_gemini_text", lambda prompt: (_ for _ in ()).throw(RuntimeError("quota 429")))
    monkeypatch.setattr(ai_enrichment, "enabled_external_providers", lambda: ["groq", "cloudflare"])
    monkeypatch.setattr(ai_enrichment, "generate_with_external_provider", lambda provider, prompt: "Groq summary" if provider == "groq" else "Cloudflare summary")
    result, provider = ai_enrichment._generate_text("safe test prompt")
    assert result == "Groq summary"
    assert provider == "groq"


def test_groq_failure_falls_back_to_cloudflare(monkeypatch):
    monkeypatch.setattr(ai_enrichment.settings, "email_external_provider_fallback_enabled", True)
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", False)
    monkeypatch.setattr(ai_enrichment, "enabled_external_providers", lambda: ["groq", "cloudflare"])

    def fake_generate(provider, prompt):
        if provider == "groq":
            raise ai_enrichment.ProviderUnavailable("HTTP 429")
        return "Cloudflare summary"

    monkeypatch.setattr(ai_enrichment, "generate_with_external_provider", fake_generate)
    result, provider = ai_enrichment._generate_text("safe test prompt")
    assert result == "Cloudflare summary"
    assert provider == "cloudflare"


def test_no_enabled_provider_fails_without_paid_fallback(monkeypatch):
    monkeypatch.setattr(ai_enrichment.settings, "email_external_provider_fallback_enabled", True)
    monkeypatch.setattr(ai_enrichment.settings, "gemini_api_key", "")
    monkeypatch.setattr(ai_enrichment.settings, "gemini_background_summaries_enabled", False)
    monkeypatch.setattr(ai_enrichment, "enabled_external_providers", lambda: [])
    try:
        ai_enrichment._generate_text("safe test prompt")
    except RuntimeError as exc:
        assert "No configured free AI provider" in str(exc)
    else:
        raise AssertionError("Expected no-provider error")
