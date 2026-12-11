from app import ai_providers


def test_external_providers_disabled_by_default(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "groq_enabled", False)
    monkeypatch.setattr(ai_providers.settings, "cloudflare_ai_enabled", False)
    assert ai_providers.enabled_external_providers() == []


def test_provider_requires_credentials(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "groq_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "groq_api_key", "")
    assert "groq" not in ai_providers.enabled_external_providers()


def test_cloudflare_requires_credentials(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "cloudflare_ai_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "cloudflare_account_id", "")
    monkeypatch.setattr(ai_providers.settings, "cloudflare_api_token", "test-token")
    assert "cloudflare" not in ai_providers.enabled_external_providers()


def test_cloudflare_rejects_model_outside_free_allowlist(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "cloudflare_ai_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "cloudflare_account_id", "test-account")
    monkeypatch.setattr(ai_providers.settings, "cloudflare_api_token", "test-token")
    monkeypatch.setattr(ai_providers.settings, "cloudflare_model", "@cf/paid/model")
    try:
        ai_providers.generate_with_external_provider("cloudflare", "test prompt")
    except ai_providers.ProviderUnavailable as exc:
        assert "allowlist" in str(exc)
    else:
        raise AssertionError("Expected disallowed Cloudflare model to be rejected")


def test_groq_rejects_model_outside_free_allowlist(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "groq_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "groq_zdr_confirmed", True)
    monkeypatch.setattr(ai_providers.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(ai_providers.settings, "groq_model", "paid-model")
    try:
        ai_providers.generate_with_external_provider("groq", "test prompt")
    except ai_providers.ProviderUnavailable as exc:
        assert "free-model allowlist" in str(exc)
    else:
        raise AssertionError("Expected disallowed Groq model to be rejected")


def test_rate_limit_is_reported_for_queue_or_fallback(monkeypatch):
    def fake_post(url, headers, body):
        raise ai_providers.ProviderUnavailable("Provider rate limit reached (HTTP 429); defer this task.")

    monkeypatch.setattr(ai_providers.settings, "groq_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "groq_zdr_confirmed", True)
    monkeypatch.setattr(ai_providers.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(ai_providers, "_post_json", fake_post)
    try:
        ai_providers.generate_with_external_provider("groq", "test prompt")
    except ai_providers.ProviderUnavailable as exc:
        assert "429" in str(exc)
    else:
        raise AssertionError("Expected provider rate limit error")
