from datetime import datetime
from zoneinfo import ZoneInfo
from app.worker import due_sync_slots, due_sync_slot_occurrences

def test_due_slots_include_missed_earlier_schedule_times():
    now = datetime(2026, 11, 16, 11, 42, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slots(now, ["08:00", "11:00", "14:00"]) == ["08:00", "11:00"]

def test_schedule_slot_not_queued_before_its_time():
    now = datetime(2026, 11, 16, 7, 59, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slots(now, ["08:00"]) == []

def test_custom_schedule_and_invalid_values():
    now = datetime(2026, 11, 16, 14, 23, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slots(now, ["14:10", "25:00", "14:10"]) == ["14:10"]

def test_sync_retry_delay_is_exponential_and_bounded():
    from app.worker import retry_delay
    from datetime import timedelta
    assert retry_delay(1) == timedelta(minutes=5)
    assert retry_delay(2) == timedelta(minutes=10)
    assert retry_delay(3) == timedelta(minutes=20)

def test_worker_lease_prevents_overlapping_runner_and_releases(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.db import Base
    import app.worker as worker

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(worker, "SessionLocal", factory)

    first = worker.acquire_worker_lease()
    assert first
    assert worker.acquire_worker_lease() is None
    # An expired lease can be reclaimed after an interrupted execution.
    from app.models import WorkerLease
    from datetime import timedelta, timezone
    db = factory()
    lease = db.get(WorkerLease, worker.WORKER_LEASE_NAME)
    lease.lease_until = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    db.close()

    second = worker.acquire_worker_lease()
    assert second and second != first
    worker.release_worker_lease(first)
    assert worker.acquire_worker_lease() is None
    worker.release_worker_lease(second)
    third = worker.acquire_worker_lease()
    assert third
    worker.release_worker_lease(third)
    engine.dispose()



def test_expired_reply_cleanup_is_strictly_scoped_to_original_created_at():
    from datetime import datetime, timezone
    from sqlalchemy.dialects import postgresql
    from app.worker import _expired_reply_draft_delete_statement

    cutoff = datetime(2026, 11, 15, tzinfo=timezone.utc)
    sql = str(_expired_reply_draft_delete_statement(cutoff).compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    ))
    assert "reply_drafts.status = 'draft'" in sql
    assert "reply_drafts.created_at <" in sql
    assert "reply_drafts.provider_sent_id IS NULL" in sql
    assert "updated_at" not in sql
    # No status outside exact 'draft' can be selected by this delete statement.
    assert "status IN" not in sql


def test_scheduled_slot_catches_up_across_midnight_with_original_date_key():
    now = datetime(2026, 12, 17, 0, 33, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slot_occurrences(now, ["20:00"]) == [("2026-12-16", "20:00")]


def test_midnight_catchup_does_not_requeue_slot_after_grace_window():
    now = datetime(2026, 12, 17, 10, 1, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slot_occurrences(now, ["20:00"]) == []


def test_midnight_catchup_respects_grace_boundary_and_current_day_slots():
    now = datetime(2026, 12, 17, 8, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slot_occurrences(now, ["20:00", "08:00"]) == [
        ("2026-12-16", "20:00"),
        ("2026-12-17", "08:00"),
    ]


def test_midnight_catchup_handles_month_boundary():
    now = datetime(2027, 1, 1, 0, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert due_sync_slot_occurrences(now, ["20:00"]) == [("2026-12-31", "20:00")]


def test_catchup_grace_uses_elapsed_time_across_dst_transition():
    from datetime import timedelta
    now = datetime(2026, 3, 8, 3, 30, tzinfo=ZoneInfo("America/New_York"))
    assert due_sync_slot_occurrences(
        now, ["13:30"], max_lateness=timedelta(hours=13)
    ) == [("2026-03-07", "13:30")]


def test_sync_job_outcome_log_contains_operational_metadata_only(caplog):
    from types import SimpleNamespace
    from app.worker import _log_sync_job_outcome

    job = SimpleNamespace(id=17, account_id=23, status="completed", attempt_count=2)
    account = SimpleNamespace(provider="gmail")

    with caplog.at_level("INFO", logger="email-assistant-worker"):
        _log_sync_job_outcome(job, account)

    assert "job_id=17" in caplog.text
    assert "account_id=23" in caplog.text
    assert "provider=gmail" in caplog.text
    assert "status=completed" in caplog.text
    assert "attempt=2" in caplog.text
    assert "subject" not in caplog.text.lower()
    assert "body" not in caplog.text.lower()




def test_stale_sending_drafts_become_uncertain_without_resend():
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.db import Base
    from app.models import User, EmailAccount, EmailMessage, ReplyDraft, ForwardDraft, OutboundDraft
    from app.worker import recover_stale_sending_drafts, STALE_SEND_MINUTES

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = factory()
    now = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    old = now - timedelta(minutes=STALE_SEND_MINUTES + 1)
    recent = now - timedelta(minutes=5)

    user = User(email="stale-send@example.test", password_hash="test")
    db.add(user)
    db.flush()
    account = EmailAccount(user_id=user.id, provider="icloud", email="sender@example.test")
    db.add(account)
    db.flush()
    message = EmailMessage(
        user_id=user.id, account_id=account.id,
        provider_message_id="source-1", thread_key="thread-1", sender="sender@example.test",
    )
    db.add(message)
    db.flush()

    stale_reply = ReplyDraft(user_id=user.id, message_id=message.id, status="sending",
                             created_at=old, updated_at=old)
    stale_forward = ForwardDraft(user_id=user.id, message_id=message.id, status="sending",
                                 updated_at=old)
    stale_outbound = OutboundDraft(user_id=user.id, account_id=account.id, status="sending",
                                   created_at=old, updated_at=old)
    recent_reply = ReplyDraft(user_id=user.id, message_id=message.id, status="sending",
                              created_at=recent, updated_at=recent)
    already_sent = OutboundDraft(user_id=user.id, account_id=account.id, status="sending",
                                 provider_sent_id="provider-accepted-1", created_at=old, updated_at=old)
    db.add_all([stale_reply, stale_forward, stale_outbound, recent_reply, already_sent])
    db.commit()

    recovered = recover_stale_sending_drafts(now=now, db_session=db)
    assert recovered == 3
    for draft in (stale_reply, stale_forward, stale_outbound, recent_reply, already_sent):
        db.refresh(draft)
    assert stale_reply.status == "send_uncertain"
    assert stale_forward.status == "send_uncertain"
    assert stale_outbound.status == "send_uncertain"
    assert recent_reply.status == "sending"
    assert already_sent.status == "sending"
    assert recover_stale_sending_drafts(now=now, db_session=db) == 0
    db.close()
    engine.dispose()


def test_scheduled_worker_lease_exceeds_workflow_timeout():
    from app.worker import SCHEDULED_RUN_TIMEOUT_MINUTES, WORKER_LEASE_MINUTES

    # The lease must outlive the Actions job timeout so a slow but active
    # scheduled batch cannot be overlapped by another runner.
    assert SCHEDULED_RUN_TIMEOUT_MINUTES == 25
    assert WORKER_LEASE_MINUTES > SCHEDULED_RUN_TIMEOUT_MINUTES
    assert WORKER_LEASE_MINUTES == 30
