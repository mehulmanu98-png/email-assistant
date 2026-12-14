import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import User, EmailAccount, EmailMessage, BlockedSender


def test_blocked_sender_is_user_scoped_app_only_and_can_be_unblocked():
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={
            "email": settings.bootstrap_email,
            "password": settings.bootstrap_password,
        })
        assert login.status_code == 200

        db = SessionLocal()
        account_id = None
        sender_address = f"blocked-{uuid.uuid4().hex}@example.com"
        try:
            user = db.scalar(select(User).where(User.email == settings.bootstrap_email.lower()))
            account = EmailAccount(
                user_id=user.id, provider="icloud",
                email=f"block-test-{uuid.uuid4().hex}@example.com",
                connection_status="connected",
            )
            db.add(account)
            db.commit()
            db.refresh(account)
            account_id = account.id
            message = EmailMessage(
                user_id=user.id, account_id=account.id,
                provider_message_id=f"block-test-{uuid.uuid4().hex}",
                thread_key=f"block-test-{uuid.uuid4().hex}",
                sender=f"Test Sender <{sender_address}>",
                recipients=account.email, subject="Blocked sender test",
                body_text="Synthetic test message",
            )
            db.add(message)
            db.commit()
            db.refresh(message)
            message_id = message.id
        finally:
            db.close()

        try:
            blocked = client.post(f"/api/messages/{message_id}/block")
            assert blocked.status_code == 200
            assert blocked.json()["blocked"] == sender_address
            assert blocked.json()["scope"] == "app_only"
            assert blocked.json()["provider_blocking"] is False

            listed = client.get("/api/blocked-senders")
            assert listed.status_code == 200
            match = next(item for item in listed.json() if item["address"] == sender_address)

            inbox = client.get("/api/messages")
            assert inbox.status_code == 200
            assert all(item["id"] != message_id for item in inbox.json())

            unblocked = client.delete(f"/api/blocked-senders/{match['id']}")
            assert unblocked.status_code == 200
            assert unblocked.json()["unblocked"] == sender_address
            assert unblocked.json()["scope"] == "app_only"

            inbox_after_unblock = client.get("/api/messages")
            assert inbox_after_unblock.status_code == 200
            assert any(item["id"] == message_id for item in inbox_after_unblock.json())
        finally:
            cleanup = SessionLocal()
            try:
                cleanup.query(BlockedSender).filter(
                    BlockedSender.address == sender_address
                ).delete(synchronize_session=False)
                if account_id is not None:
                    account = cleanup.get(EmailAccount, account_id)
                    if account:
                        cleanup.delete(account)
                cleanup.commit()
            finally:
                cleanup.close()
