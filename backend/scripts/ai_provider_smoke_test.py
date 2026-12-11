"""One-off provider smoke test using synthetic text only; never reads mailbox data."""
from app.ai_providers import generate_with_external_provider, ProviderUnavailable

PROMPT = "Reply with exactly: provider connection successful. This is a synthetic connectivity test; do not add details."

for provider in ("groq", "cloudflare"):
    try:
        result = generate_with_external_provider(provider, PROMPT)
        print(f"{provider}: success; response_received={bool(result)}")
    except Exception as exc:
        print(f"{provider}: failed; error_type={type(exc).__name__}; detail={str(exc)[:300]}")
