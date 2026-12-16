import hashlib
from datetime import timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.main import record_email_open, list_read_receipts
from app.models import EmailOpenTracking, User, EmailAccount, EmailMessage, OutboundDraft, ReplyDraft, ExternalSentMessage


def make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = factory()
    user = User(email="tracking-test@example.com", password_hash="test")
    db.add(user)
    db.commit()
    db.refresh(user)
    return engine, db, user


def test_valid_open_records_count_and_first_last_timestamps():
    engine, db, user = make_db()
    token = "a-long-random-test-token"
    row = EmailOpenTracking(
        user_id=user.id,
        draft_kind="outbound",
        draft_id=1,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    response = record_email_open(row.id, token, db)

    db.refresh(row)
    assert response.status_code == 200
    assert response.media_type == "image/gif"
    assert row.detected_count == 1
    assert row.first_detected_at is not None
    assert row.last_detected_at is not None

    first_seen = row.first_detected_at
    record_email_open(row.id, token, db)
    db.refresh(row)
    assert row.detected_count == 2
    assert row.first_detected_at == first_seen
    assert row.last_detected_at >= first_seen
    db.close()
    engine.dispose()


def test_invalid_or_disabled_tracking_token_does_not_increment():
    engine, db, user = make_db()
    token = "another-random-test-token"
    row = EmailOpenTracking(
        user_id=user.id,
        draft_kind="reply",
        draft_id=2,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        enabled=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    record_email_open(row.id, "wrong-token", db)
    record_email_open(row.id, token, db)
    db.refresh(row)
    assert row.detected_count == 0
    assert row.first_detected_at is None
    db.close()
    engine.dispose()


def test_each_valid_pixel_request_is_persisted_as_its_own_event():
    from app.models import EmailOpenEvent

    engine, db, user = make_db()
    token = "event-test-token-with-sufficient-entropy"
    row = EmailOpenTracking(
        user_id=user.id, draft_kind="reply", draft_id=23,
        token_hash=hashlib.sha256(token.encode()).hexdigest(), enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    record_email_open(row.id, token, db)
    record_email_open(row.id, token, db)
    events = db.scalars(
        select(EmailOpenEvent).where(
            EmailOpenEvent.user_id == user.id,
            EmailOpenEvent.tracking_id == row.id,
        ).order_by(EmailOpenEvent.detected_at.asc(), EmailOpenEvent.id.asc())
    ).all()
    db.refresh(row)
    assert row.detected_count == 2
    assert len(events) == 2
    assert events[0].detected_at <= events[1].detected_at
    assert all(event.user_id == user.id for event in events)
    db.close()
    engine.dispose()


def test_read_receipts_are_scoped_to_authenticated_user():
    from app.models import EmailOpenEvent

    engine, db, user = make_db()
    other = User(email="other-tracking-test@example.com", password_hash="test")
    db.add(other)
    db.commit()
    db.refresh(other)
    account = EmailAccount(user_id=user.id, provider="icloud", email="tracking-test@example.com")
    db.add(account)
    db.commit()
    db.refresh(account)
    sent_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    draft = OutboundDraft(
        user_id=user.id, account_id=account.id, to_json=["recipient@example.com"],
        subject="Tracked test", body="Test body", status="sent",
        provider_sent_id="provider-message-1", sent_at=sent_at,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    source = EmailMessage(
        user_id=user.id, account_id=account.id, provider_message_id="source-message-1",
        thread_key="thread-1", sender="Sender <sender@example.com>",
        recipients=user.email, subject="Original subject",
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    reply = ReplyDraft(
        user_id=user.id, message_id=source.id, to_json=["sender@example.com"],
        subject="Re: Original subject", body="A separate reply", status="sent",
        provider_sent_id="provider-reply-1", sent_at=sent_at,
    )
    db.add(reply)
    db.commit()
    db.refresh(reply)
    own = EmailOpenTracking(
        user_id=user.id, draft_kind="outbound", draft_id=draft.id,
        provider_message_id="provider-message-1",
        token_hash=hashlib.sha256(b"own-token").hexdigest(), enabled=True,
        detected_count=1,
    )
    own_reply = EmailOpenTracking(
        user_id=user.id, draft_kind="reply", draft_id=reply.id,
        provider_message_id="provider-reply-1",
        token_hash=hashlib.sha256(b"reply-token").hexdigest(), enabled=True,
        detected_count=1,
    )
    foreign = EmailOpenTracking(
        user_id=other.id, draft_kind="reply", draft_id=2,
        token_hash=hashlib.sha256(b"foreign-token").hexdigest(), enabled=True,
        detected_count=1,
    )
    db.add_all([own, own_reply, foreign])
    db.commit()
    db.refresh(own)
    db.refresh(foreign)
    db.add_all([
        EmailOpenEvent(user_id=user.id, tracking_id=own.id),
        EmailOpenEvent(user_id=user.id, tracking_id=own_reply.id),
        EmailOpenEvent(user_id=other.id, tracking_id=foreign.id),
    ])
    db.commit()

    # An orphaned historical row must not be presented as a sent message.
    orphan = EmailOpenTracking(
        user_id=user.id, draft_kind="outbound", draft_id=0,
        token_hash=hashlib.sha256(b"orphan-token").hexdigest(), enabled=False,
    )
    db.add(orphan)
    db.commit()

    receipts = list_read_receipts(user, db)
    assert len(receipts) == 2
    by_kind = {item["kind"]: item for item in receipts}
    assert by_kind["outbound"]["tracking_id"] == own.id
    assert by_kind["reply"]["tracking_id"] == own_reply.id
    assert by_kind["outbound"]["sent_at"].replace(tzinfo=timezone.utc) == sent_at
    assert by_kind["outbound"]["recipient"] == "recipient@example.com"
    assert len(by_kind["outbound"]["open_events"]) == 1
    assert len(by_kind["reply"]["open_events"]) == 1
    db.close()
    engine.dispose()



def test_read_receipts_include_external_and_ambiguous_messages_as_unavailable():
    engine, db, user = make_db()
    account = EmailAccount(user_id=user.id, provider="icloud", email="inventory@example.com")
    db.add(account)
    db.commit()
    db.refresh(account)

    uncertain = OutboundDraft(
        user_id=user.id, account_id=account.id, to_json=["uncertain@example.com"],
        subject="Provider outcome unclear", body="Do not expose this body",
        status="send_uncertain", provider_sent_id=None,
    )
    db.add(uncertain)
    external = ExternalSentMessage(
        user_id=user.id, account_id=account.id, provider_message_id="external-provider-id",
        thread_key="external-thread", sender="inventory@example.com",
        recipients_json=["external@example.com"], cc_json=[], subject="External sent",
        body_text="Do not expose external body", body_html="",
    )
    db.add(external)
    db.commit()

    receipts = list_read_receipts(user, db)
    by_kind = {item["kind"]: item for item in receipts}
    assert "outbound" in by_kind and "external" in by_kind
    assert by_kind["outbound"]["status"] == "send_uncertain"
    assert by_kind["outbound"]["tracking_status"] == "unavailable"
    assert by_kind["external"]["tracking_status"] == "unavailable"
    assert by_kind["external"]["recipient"] == "external@example.com"
    assert all("body" not in item for item in receipts)
    assert all(item["detected_open_count"] == 0 for item in receipts)
    db.close()
    engine.dispose()



def test_read_receipts_deduplicate_provider_ids_only_within_same_account():
    engine, db, user = make_db()
    first = EmailAccount(user_id=user.id, provider="icloud", email="first@example.com")
    second = EmailAccount(user_id=user.id, provider="icloud", email="second@example.com")
    db.add_all([first, second])
    db.commit()
    db.refresh(first)
    db.refresh(second)

    sent = OutboundDraft(
        user_id=user.id, account_id=first.id, to_json=["first-recipient@example.com"],
        subject="App send", body="private", status="sent",
        provider_sent_id="same-provider-id",
    )
    external = ExternalSentMessage(
        user_id=user.id, account_id=second.id, provider_message_id="same-provider-id",
        thread_key="external-thread", sender=second.email,
        recipients_json=["second-recipient@example.com"], cc_json=[],
        subject="External send", body_text="private", body_html="",
    )
    db.add_all([sent, external])
    db.commit()

    receipts = list_read_receipts(user, db)
    assert {item["kind"] for item in receipts} == {"outbound", "external"}
    assert {item["recipient"] for item in receipts} == {
        "first-recipient@example.com", "second-recipient@example.com"
    }
    assert all(item["tracking_status"] == "unavailable" for item in receipts)
    assert all("body" not in item for item in receipts)
    db.close()
    engine.dispose()
