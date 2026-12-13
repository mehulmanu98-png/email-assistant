"""One-off provider smoke test using synthetic text only; never reads mailbox data.

This check is intentionally separate from pytest and never accesses mailbox content.
"""
import sys

from app.ai_providers import generate_with_external_provider

PROMPT = "Reply with exactly: provider connection successful. This is a synthetic connectivity test; do not add details."
failures = []

for provider in ("groq", "cloudflare"):
    try:
        result = generate_with_external_provider(provider, PROMPT)
        print(f"{provider}: success; response_received={bool(result)}")
    except Exception as exc:
        failures.append(provider)
        print(f"{provider}: failed; error_type={type(exc).__name__}; detail={str(exc)[:300]}")

if failures:
    print("Provider smoke test failed for: " + ", ".join(failures))
    sys.exit(1)
