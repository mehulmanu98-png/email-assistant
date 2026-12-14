from app.security import hash_password, verify_password

def test_password_hash_verifies_correct_password():
    encoded = hash_password("a-long-test-password-123")
    assert verify_password("a-long-test-password-123", encoded)
    assert not verify_password("not-the-same-password", encoded)

def test_password_hash_uses_a_unique_salt():
    assert hash_password("a-long-test-password-123") != hash_password("a-long-test-password-123")


from jose import jwt
from app.config import settings
from app.security import create_access_token


def test_access_token_carries_auth_version():
    token = create_access_token(42, auth_version=7)
    payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    assert payload["sub"] == "42"
    assert payload["ver"] == 7


from types import SimpleNamespace
from fastapi import HTTPException
from starlette.requests import Request
from app.security import current_user


def test_revoked_session_is_rejected():
    token = create_access_token(42, auth_version=0)
    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/api/auth/me",
        "headers": [(b"cookie", f"ea_session={token}".encode())],
    })

    class FakeDB:
        def scalar(self, _query):
            return SimpleNamespace(id=42, auth_version=1)

    try:
        current_user(request, db=FakeDB())
        assert False, "A token from an older auth version must be rejected."
    except HTTPException as exc:
        assert exc.status_code == 401
        assert "revoked" in exc.detail.lower()
