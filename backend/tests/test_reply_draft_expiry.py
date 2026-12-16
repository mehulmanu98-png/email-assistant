from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.main import create_draft
from app.models import EmailAccount, EmailMessage, ReplyDraft, User
from app.worker import cleanup_expired_reply_drafts


def make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = factory()
    user = User(email="reply-expiry@example.com", password_hash="test")
    db.add(user)
    db.commit()
    db.refresh(user)
    account = EmailAccount(user_id=user.id, provider="icloud", email=user.email)
    db.add(account)
    db.commit()
    db.refresh(account)
    message = EmailMessage(
        user_id=user.id,
        account_id=account.id,
        provider_message_id="source-message-1",
        thread_key="thread-1",
        sender="Sender <sender@example.com>",
        recipients=user.email,
        subject="Original subject",
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return engine, db, user, message


def test_expired_unsent_reply_draft_is_replaced_on_prepare():
    engine, db, user, message = make_db()
    old = ReplyDraft(
        user_id=user.id,
        message_id=message.id,
        to_json=["sender@example.com"],
        subject="Re: Original subject",
        body="An old unsent draft",
        status="draft",
        created_at=datetime.now(timezone.utc) - timedelta(days=31),
    )
    db.add(old)
    db.commit()
    result = create_draft(message.id, user, db)

    assert result["body"] == ""
    remaining = db.scalars(select(ReplyDraft).where(
        ReplyDraft.user_id == user.id,
        ReplyDraft.message_id == message.id,
    )).all()
    assert len(remaining) == 1
    assert remaining[0].created_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc) - timedelta(days=1)
    db.close()
    engine.dispose()


def test_recent_edited_reply_draft_is_preserved_on_prepare():
    engine, db, user, message = make_db()
    created = datetime.now(timezone.utc) - timedelta(days=29)
    edited = ReplyDraft(
        user_id=user.id,
        message_id=message.id,
        to_json=["sender@example.com"],
        subject="Re: Original subject",
        body="My carefully edited reply",
        status="draft",
        created_at=created,
    )
    db.add(edited)
    db.commit()
    edited_id = edited.id

    result = create_draft(message.id, user, db)

    assert result["id"] == edited_id
    assert result["body"] == "My carefully edited reply"
    db.close()
    engine.dispose()



def test_automatic_cleanup_removes_only_expired_unsent_reply_drafts():
    from app.models import ForwardDraft, OutboundDraft

    engine, db, user, message = make_db()
    now = datetime.now(timezone.utc)
    expired = ReplyDraft(
        user_id=user.id, message_id=message.id, to_json=["sender@example.com"],
        subject="Re: Original subject", body="Expired but edited recently",
        status="draft", created_at=now - timedelta(days=31),
        updated_at=now - timedelta(minutes=1),
    )
    boundary = ReplyDraft(
        user_id=user.id, message_id=message.id, to_json=["sender@example.com"],
        subject="Re: Original subject", body="Exactly at retention boundary",
        status="draft", created_at=now - timedelta(days=30),
    )
    legacy_missing_created_at = ReplyDraft(
        user_id=user.id, message_id=message.id, to_json=["sender@example.com"],
        subject="Re: Original subject", body="Legacy row without created_at",
        status="draft", created_at=None, updated_at=now - timedelta(days=31),
    )
    sent = ReplyDraft(
        user_id=user.id, message_id=message.id, to_json=["sender@example.com"],
        subject="Re: Original subject", body="Already sent",
        status="sent", provider_sent_id="provider-sent",
        created_at=now - timedelta(days=60),
    )
    uncertain = ReplyDraft(
        user_id=user.id, message_id=message.id, to_json=["sender@example.com"],
        subject="Re: Original subject", body="Send outcome uncertain",
        status="send_uncertain", created_at=now - timedelta(days=60),
    )
    db.add_all([expired, boundary, legacy_missing_created_at, sent, uncertain])
    db.commit()
    expired_id, boundary_id, legacy_id, sent_id, uncertain_id = (
        expired.id, boundary.id, legacy_missing_created_at.id, sent.id, uncertain.id
    )
    deleted = cleanup_expired_reply_drafts(now=now, db_session=db)
    db.close()

    check = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    remaining_ids = set(check.scalars(select(ReplyDraft.id)).all())
    assert deleted == 1
    assert expired_id not in remaining_ids
    assert legacy_id not in remaining_ids
    assert {boundary_id, sent_id, uncertain_id}.issubset(remaining_ids)
    check.close()
    engine.dispose()


def test_reply_cleanup_rejects_nonstandard_retention_period():
    import pytest

    with pytest.raises(ValueError, match="fixed at 30 days"):
        cleanup_expired_reply_drafts(retention_days=31)
