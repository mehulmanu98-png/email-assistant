from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app import worker
from app.models import EmailAccount, EmailOpenTracking, OutboundDraft, User


def make_worker_db(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(worker, "SessionLocal", factory)
    db = factory()
    user = User(email="send-tracking@example.com", password_hash="test")
    db.add(user)
    db.commit()
    db.refresh(user)
    account = EmailAccount(user_id=user.id, provider="icloud", email=user.email)
    db.add(account)
    db.commit()
    db.refresh(account)
    draft = OutboundDraft(
        user_id=user.id,
        account_id=account.id,
        to_json=["recipient@example.com"],
        subject="Approved test",
        body="This is a mocked send.",
        status="queued",
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return engine, factory, db, draft


def test_tracking_activates_only_after_provider_returns_message_id(monkeypatch):
    engine, factory, db, draft = make_worker_db(monkeypatch)
    monkeypatch.setattr(worker, "send_icloud", lambda *args, **kwargs: "provider-message-accepted")

    assert worker.run_send_once() is True
    db.expire_all()

    saved = db.get(OutboundDraft, draft.id)
    tracking = db.scalar(select(EmailOpenTracking).where(
        EmailOpenTracking.user_id == saved.user_id,
        EmailOpenTracking.draft_kind == "outbound",
        EmailOpenTracking.draft_id == saved.id,
    ))
    assert saved.status == "sent"
    assert saved.sent_at is not None
    assert saved.provider_sent_id == "provider-message-accepted"
    assert tracking is not None
    assert tracking.enabled is True
    assert tracking.provider_message_id == saved.provider_sent_id
    db.close()
    engine.dispose()


def test_ambiguous_provider_result_keeps_tracking_disabled(monkeypatch):
    engine, factory, db, draft = make_worker_db(monkeypatch)

    def ambiguous_send(*args, **kwargs):
        raise TimeoutError("mock provider timeout")

    monkeypatch.setattr(worker, "send_icloud", ambiguous_send)

    assert worker.run_send_once() is True
    db.expire_all()

    saved = db.get(OutboundDraft, draft.id)
    tracking = db.scalar(select(EmailOpenTracking).where(
        EmailOpenTracking.user_id == saved.user_id,
        EmailOpenTracking.draft_kind == "outbound",
        EmailOpenTracking.draft_id == saved.id,
    ))
    assert saved.status == "send_uncertain"
    assert saved.sent_at is None
    assert saved.provider_sent_id is None
    assert tracking is not None
    assert tracking.enabled is False
    assert tracking.provider_message_id is None
    db.close()
    engine.dispose()


def test_existing_tracking_attempt_prevents_automatic_resend(monkeypatch):
    from app.models import EmailOpenTracking

    engine, factory, db, draft = make_worker_db(monkeypatch)
    db.add(EmailOpenTracking(
        user_id=draft.user_id,
        draft_kind="outbound",
        draft_id=draft.id,
        token_hash="a" * 64,
        enabled=False,
    ))
    db.commit()

    def must_not_send(*args, **kwargs):
        raise AssertionError("A draft with a prior tracking attempt must not be resent automatically.")

    monkeypatch.setattr(worker, "send_icloud", must_not_send)
    assert worker.run_send_once() is True
    db.expire_all()

    saved = db.get(OutboundDraft, draft.id)
    tracking_rows = db.scalars(select(EmailOpenTracking).where(
        EmailOpenTracking.user_id == saved.user_id,
        EmailOpenTracking.draft_kind == "outbound",
        EmailOpenTracking.draft_id == saved.id,
    )).all()
    assert saved.status == "send_uncertain"
    assert len(tracking_rows) == 1
    assert tracking_rows[0].enabled is False
    assert tracking_rows[0].provider_message_id is None
    db.close()
    engine.dispose()


def test_tracking_identity_is_unique_per_user_kind_and_draft():
    from sqlalchemy.exc import IntegrityError
    from app.models import EmailOpenTracking

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = factory()
    user = User(email="tracking-unique@example.com", password_hash="test")
    db.add(user)
    db.commit()
    db.refresh(user)
    db.add(EmailOpenTracking(user_id=user.id, draft_kind="reply", draft_id=42, token_hash="b" * 64))
    db.commit()
    db.add(EmailOpenTracking(user_id=user.id, draft_kind="reply", draft_id=42, token_hash="c" * 64))
    try:
        db.commit()
        raise AssertionError("Duplicate tracking identity should be rejected.")
    except IntegrityError:
        db.rollback()
    db.close()
    engine.dispose()
