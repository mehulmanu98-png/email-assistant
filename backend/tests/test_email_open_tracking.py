import hashlib

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.main import record_email_open, list_read_receipts
from app.models import EmailOpenTracking, User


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
    own = EmailOpenTracking(
        user_id=user.id, draft_kind="outbound", draft_id=1,
        token_hash=hashlib.sha256(b"own-token").hexdigest(), enabled=True,
        detected_count=1,
    )
    foreign = EmailOpenTracking(
        user_id=other.id, draft_kind="reply", draft_id=2,
        token_hash=hashlib.sha256(b"foreign-token").hexdigest(), enabled=True,
        detected_count=1,
    )
    db.add_all([own, foreign])
    db.commit()
    db.refresh(own)
    db.refresh(foreign)
    db.add_all([
        EmailOpenEvent(user_id=user.id, tracking_id=own.id),
        EmailOpenEvent(user_id=other.id, tracking_id=foreign.id),
    ])
    db.commit()

    receipts = list_read_receipts(user, db)
    assert len(receipts) == 1
    assert receipts[0]["tracking_id"] == own.id
    assert len(receipts[0]["open_events"]) == 1
    db.close()
    engine.dispose()
