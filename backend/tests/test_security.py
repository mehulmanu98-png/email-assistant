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
