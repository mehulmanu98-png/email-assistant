from app import ai_providers


def test_external_providers_disabled_by_default(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "groq_enabled", False)
    monkeypatch.setattr(ai_providers.settings, "cloudflare_ai_enabled", False)
    monkeypatch.setattr(ai_providers.settings, "openrouter_enabled", False)
    assert ai_providers.enabled_external_providers() == []


def test_provider_requires_credentials(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "groq_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "groq_api_key", "")
    assert "groq" not in ai_providers.enabled_external_providers()


def test_openrouter_requires_free_model_id(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "openrouter_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(ai_providers.settings, "openrouter_model", "some/paid-model")
    assert "openrouter" not in ai_providers.enabled_external_providers()


def test_openrouter_enforces_zdr_and_no_data_collection(monkeypatch):
    monkeypatch.setattr(ai_providers.settings, "openrouter_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(ai_providers.settings, "openrouter_model", "example/model:free")
    captured = {}

    def fake_post(url, headers, body):
        captured.update(body)
        return {"choices": [{"message": {"content": "A useful summary"}}]}

    monkeypatch.setattr(ai_providers, "_post_json", fake_post)
    assert ai_providers.generate_with_external_provider("openrouter", "test prompt") == "A useful summary"
    assert captured["provider"]["zdr"] is True
    assert captured["provider"]["data_collection"] == "deny"
    assert captured["provider"]["allow_fallbacks"] is False


def test_rate_limit_is_not_retried_or_paid_fallback(monkeypatch):
    def fake_post(url, headers, body):
        raise ai_providers.ProviderUnavailable("Provider rate limit reached (HTTP 429); defer this task.")

    monkeypatch.setattr(ai_providers.settings, "groq_enabled", True)
    monkeypatch.setattr(ai_providers.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(ai_providers, "_post_json", fake_post)
    try:
        ai_providers.generate_with_external_provider("groq", "test prompt")
    except ai_providers.ProviderUnavailable as exc:
        assert "429" in str(exc)
    else:
        raise AssertionError("Expected provider rate limit error")
