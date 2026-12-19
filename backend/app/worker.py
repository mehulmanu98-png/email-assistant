import argparse
import logging
import re
import secrets
import hashlib
import time
from datetime import datetime, timedelta, timezone, time as datetime_time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, or_, delete, update
from sqlalchemy.exc import IntegrityError
from .db import SessionLocal, init_db
from .models import SyncJob, EmailAccount, ScheduleRun, UserSettings, WorkerLease, ReplyDraft, ForwardDraft, OutboundDraft, EmailMessage, ActivityLog, EmailOpenTracking
from .providers import sync_icloud, sync_icloud_sent, sync_icloud_trash, send_icloud, send_icloud_forward
from .gmail import sync_gmail, sync_gmail_sent, sync_gmail_trash, send_gmail, send_gmail_forward
from .conversation_sync import append_linked_email_messages
from .config import settings
from .ai_enrichment import enrich_synced_messages

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("email-assistant-worker")
MAX_SYNC_ATTEMPTS = 3
WORKER_LEASE_NAME = "mailbox-sync"
# Keep the database lease beyond GitHub Actions' 25-minute scheduled-job timeout.
SCHEDULED_RUN_TIMEOUT_MINUTES = 25
WORKER_LEASE_MINUTES = SCHEDULED_RUN_TIMEOUT_MINUTES + 5


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def acquire_worker_lease() -> str | None:
    """Claim the singleton mailbox worker lease in Neon before processing jobs."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        lease = db.scalar(
            select(WorkerLease).where(WorkerLease.lease_name == WORKER_LEASE_NAME).with_for_update()
        )
        if lease and _as_utc(lease.lease_until) > now:
            return None
        if lease:
            lease.owner_token = token
            lease.lease_until = now + timedelta(minutes=WORKER_LEASE_MINUTES)
        else:
            db.add(WorkerLease(
                lease_name=WORKER_LEASE_NAME,
                owner_token=token,
                lease_until=now + timedelta(minutes=WORKER_LEASE_MINUTES)
            ))
        try:
            db.commit()
        except IntegrityError:
            # Two first-time invocations raced to create the unique singleton row.
            db.rollback()
            return None
        return token
    finally:
        db.close()


def release_worker_lease(token: str) -> None:
    """Release only the lease owned by this execution; never clear another runner's lock."""
    db = SessionLocal()
    try:
        lease = db.scalar(select(WorkerLease).where(
            WorkerLease.lease_name == WORKER_LEASE_NAME,
            WorkerLease.owner_token == token
        ).with_for_update())
        if lease:
            db.delete(lease)
            db.commit()
    finally:
        db.close()


def retry_delay(attempt_count: int) -> timedelta:
    """Bound transient sync retries with short exponential backoff."""
    return timedelta(minutes=5 * (2 ** max(0, attempt_count - 1)))



def _expired_reply_draft_delete_statement(cutoff):
    """Only delete untouched-by-status, unsent reply drafts older than their original creation time."""
    return delete(ReplyDraft).where(
        ReplyDraft.status == "draft",
        ReplyDraft.created_at.is_not(None),
        ReplyDraft.created_at < cutoff,
        ReplyDraft.provider_sent_id.is_(None),
    )


def cleanup_expired_reply_drafts(
    now: datetime | None = None,
    retention_days: int = 30,
    db_session=None,
) -> int:
    """Automatically remove only expired unsent ReplyDraft rows; updated_at never extends expiry.

    A caller-owned session may be supplied for deterministic tests or orchestration.
    Production scheduler calls omit it and receive a short-lived SessionLocal session.
    """
    if retention_days != 30:
        raise ValueError("Reply draft retention is fixed at 30 days.")
    current = now or datetime.now(timezone.utc)
    cutoff = _as_utc(current) - timedelta(days=30)
    owns_session = db_session is None
    db = db_session or SessionLocal()
    try:
        result = db.execute(_expired_reply_draft_delete_statement(cutoff))
        deleted = max(0, result.rowcount or 0)
        db.commit()
        if deleted:
            log.info("Removed %s expired unsent reply draft(s).", deleted)
        return deleted
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()



# An interrupted provider call has an unknowable outcome. Mark stale attempts
# uncertain for manual review; never put them back into the send queue.
STALE_SEND_MINUTES = SCHEDULED_RUN_TIMEOUT_MINUTES + 10


def recover_stale_sending_drafts(
    now: datetime | None = None,
    stale_minutes: int = STALE_SEND_MINUTES,
    db_session=None,
) -> int:
    """Mark abandoned sending drafts uncertain without automatically resending."""
    if stale_minutes < SCHEDULED_RUN_TIMEOUT_MINUTES:
        raise ValueError("Stale-send recovery cutoff cannot be shorter than the scheduled runner timeout.")
    current = _as_utc(now or datetime.now(timezone.utc))
    cutoff = current - timedelta(minutes=stale_minutes)
    owns_session = db_session is None
    db = db_session or SessionLocal()
    total = 0
    try:
        for draft_model in (ReplyDraft, ForwardDraft, OutboundDraft):
            result = db.execute(
                update(draft_model)
                .where(
                    draft_model.status == "sending",
                    draft_model.updated_at < cutoff,
                    draft_model.provider_sent_id.is_(None),
                )
                .values(status="send_uncertain")
                .execution_options(synchronize_session=False)
            )
            total += max(0, result.rowcount or 0)
        db.commit()
        if total:
            log.warning("Marked %s stale outgoing draft(s) send_uncertain; no automatic resend was attempted.", total)
        return total
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()


def due_sync_slots(now_local: datetime, times: list[str]) -> list[str]:
    """Return every configured slot due today; late runners catch up missed slots."""
    if now_local.tzinfo is None:
        raise ValueError("now_local must be timezone-aware")
    due = []
    for raw in times:
        value = str(raw).strip()
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            log.warning("Ignoring invalid mailbox sync time %r", value)
            continue
        hour, minute = map(int, value.split(":"))
        scheduled = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if scheduled <= now_local:
            due.append(value)
    return sorted(set(due))


def due_sync_slot_occurrences(
    now_local: datetime,
    times: list[str],
    max_lateness: timedelta = timedelta(hours=14),
) -> list[tuple[str, str]]:
    """Return due (local-date, slot) pairs, including recent slots across midnight.

    The 14-hour grace covers the normal overnight gap between the final 20:00
    slot and the next morning's 08:00 slot. The date is part of the idempotency
    key so a delayed run cannot silently discard yesterday's final slot or
    re-enqueue it on every later invocation.
    """
    if now_local.tzinfo is None:
        raise ValueError("now_local must be timezone-aware")
    if max_lateness < timedelta(0):
        raise ValueError("max_lateness cannot be negative")

    occurrences = []
    for raw in times:
        value = str(raw).strip()
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            log.warning("Ignoring invalid mailbox sync time %r", value)
            continue
        hour, minute = map(int, value.split(":"))
        slot_time = datetime_time(hour, minute)
        for days_back in (1, 0):
            slot_date = (now_local - timedelta(days=days_back)).date()
            scheduled = datetime.combine(slot_date, slot_time, tzinfo=now_local.tzinfo)
            lateness = _as_utc(now_local) - _as_utc(scheduled)
            if timedelta(0) <= lateness <= max_lateness:
                occurrences.append((slot_date.isoformat(), value))
    return sorted(set(occurrences))


def _log_sync_job_outcome(job: SyncJob, account: EmailAccount | None) -> None:
    """Log operational outcome identifiers only; never include mailbox content."""
    log.info(
        "Mailbox sync job outcome job_id=%s account_id=%s provider=%s status=%s attempt=%s",
        job.id,
        job.account_id,
        getattr(account, "provider", "unknown"),
        job.status,
        job.attempt_count or 0,
    )


def run_once() -> bool:
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        job = db.scalar(select(SyncJob).where(
            SyncJob.status == "queued",
            or_(SyncJob.available_at.is_(None), SyncJob.available_at <= now)
        ).order_by(SyncJob.id).with_for_update(skip_locked=True))
        if not job:
            return False
        job.status = "running"
        job.attempt_count = (job.attempt_count or 0) + 1
        db.commit()
        account = db.get(EmailAccount, job.account_id)
        if not account or account.connection_status == "disconnected":
            job.status = "failed"
            job.details = "Account is disconnected."
            db.add(ActivityLog(user_id=job.user_id, category="mailbox_sync", severity="error",
                               message=f"Mailbox sync job #{job.id} failed: account is disconnected."))
            db.commit()
            _log_sync_job_outcome(job, account)
            return True
        try:
            if account.provider == "icloud":
                count = sync_icloud(db, account)
                trash_count = sync_icloud_trash(db, account)
                sent_count = sync_icloud_sent(db, account)
            elif account.provider == "gmail":
                count = sync_gmail(db, account, settings.max_messages_per_sync)
                trash_count = sync_gmail_trash(db, account)
                sent_count = sync_gmail_sent(db, account)
            else:
                raise RuntimeError("Unsupported provider.")
            linked_updates = append_linked_email_messages(db, account.id)
            enrichment = enrich_synced_messages(db, account, batch_size=10)
            job.status = "completed"
            job.details = (
                f"Imported {count} inbox messages, reconciled {trash_count} Trash messages, and imported {sent_count} external sent messages; appended {linked_updates} new message(s) "
                f"to linked conversations; AI summaries processed {enrichment.get('processed', 0)}, "
                f"failed {enrichment.get('failed', 0)}."
                + (f" AI skipped: {enrichment['skipped']}." if enrichment.get("skipped") else "")
            )
        except Exception as exc:
            if job.attempt_count < MAX_SYNC_ATTEMPTS:
                delay = retry_delay(job.attempt_count)
                job.status = "queued"
                job.available_at = datetime.now(timezone.utc) + delay
                job.details = f"Sync attempt {job.attempt_count} failed ({type(exc).__name__}); retry queued."
                log.warning("Sync attempt %s failed for account %s; retry in %s (%s)",
                            job.attempt_count, account.id, delay, type(exc).__name__)
            else:
                job.status = "failed"
                job.details = f"Sync failed after {job.attempt_count} attempts ({type(exc).__name__}). Check account connection and server configuration."
                account.connection_status = "error"
                log.warning("Sync failed permanently for account %s (%s)", account.id, type(exc).__name__)
        db.add(ActivityLog(
            user_id=job.user_id, category="mailbox_sync",
            severity="error" if job.status == "failed" else ("warning" if job.status == "queued" else "info"),
            message=f"Mailbox sync job #{job.id} {job.status}: {job.details}",
        ))
        db.commit()
        _log_sync_job_outcome(job, account)
        return True
    finally:
        db.close()



def run_send_once() -> bool:
    """Send one user-approved draft from the background runner.

    A draft is changed to 'sending' and committed before network I/O. If the
    provider result is ambiguous, it is marked 'send_uncertain' and is never
    automatically retried, preventing duplicate outgoing email.
    """
    db = SessionLocal()
    try:
        candidates = [
            db.scalar(select(ReplyDraft).where(ReplyDraft.status == "queued")
                      .order_by(ReplyDraft.id).limit(1).with_for_update(skip_locked=True)),
            db.scalar(select(ForwardDraft).where(ForwardDraft.status == "queued")
                      .order_by(ForwardDraft.id).limit(1).with_for_update(skip_locked=True)),
            db.scalar(select(OutboundDraft).where(OutboundDraft.status == "queued")
                      .order_by(OutboundDraft.id).limit(1).with_for_update(skip_locked=True)),
        ]
        draft = next((item for item in candidates if item is not None), None)
        if draft is None:
            return False
        draft.status = "sending"
        db.commit()

        if isinstance(draft, OutboundDraft):
            account = db.scalar(select(EmailAccount).where(
                EmailAccount.id == draft.account_id,
                EmailAccount.user_id == draft.user_id,
                EmailAccount.connection_status != "disconnected",
            ))
            source = None
        else:
            source = db.scalar(select(EmailMessage).where(
                EmailMessage.id == draft.message_id,
                EmailMessage.user_id == draft.user_id,
            ))
            account = db.get(EmailAccount, source.account_id) if source else None
            if account and (account.user_id != draft.user_id or account.connection_status == "disconnected"):
                account = None

        if not account:
            draft.status = "failed"
            db.commit()
            log.warning("Approved send draft %s could not be sent because its source account is unavailable.", draft.id)
            return True

        tracking_kind = "reply" if isinstance(draft, ReplyDraft) else "forward" if isinstance(draft, ForwardDraft) else "outbound"
        prior_tracking = db.scalar(select(EmailOpenTracking).where(
            EmailOpenTracking.user_id == draft.user_id,
            EmailOpenTracking.draft_kind == tracking_kind,
            EmailOpenTracking.draft_id == draft.id,
        ).with_for_update())
        if prior_tracking:
            # A previous worker may have stopped between token creation and provider
            # confirmation. Its outcome cannot be inferred safely, so never resend.
            draft.status = "send_uncertain"
            db.commit()
            log.warning(
                "Approved send draft %s already has a tracking attempt; automatic resend refused.",
                draft.id,
            )
            return True

        tracking_token = secrets.token_urlsafe(32)
        tracking = EmailOpenTracking(
            user_id=draft.user_id, draft_kind=tracking_kind, draft_id=draft.id,
            token_hash=hashlib.sha256(tracking_token.encode()).hexdigest(), enabled=False,
        )
        db.add(tracking)
        db.commit()
        tracking_url = settings.frontend_origin.rstrip("/") + f"/api/open/{tracking.id}/{tracking_token}"

        try:
            if isinstance(draft, ForwardDraft):
                if not source:
                    raise RuntimeError("Original message unavailable.")
                if account.provider == "icloud":
                    provider_id = send_icloud_forward(
                        account, list(draft.to_json or []), list(draft.cc_json or []),
                        list(draft.bcc_json or []), draft.subject, draft.body, source,
                        draft.include_attachments, tracking_url,
                    )
                elif account.provider == "gmail":
                    provider_id = send_gmail_forward(
                        db, account, list(draft.to_json or []), list(draft.cc_json or []),
                        list(draft.bcc_json or []), draft.subject, draft.body, source,
                        draft.include_attachments, tracking_url,
                    )
                else:
                    raise RuntimeError("Unsupported provider.")
            elif isinstance(draft, ReplyDraft):
                if not source:
                    raise RuntimeError("Original message unavailable.")
                if account.provider == "icloud":
                    provider_id = send_icloud(
                        account, list(draft.to_json or []), list(draft.cc_json or []),
                        list(draft.bcc_json or []), draft.subject, draft.body, source, tracking_url=tracking_url,
                    )
                elif account.provider == "gmail":
                    provider_id = send_gmail(
                        db, account, list(draft.to_json or []), list(draft.cc_json or []),
                        list(draft.bcc_json or []), draft.subject, draft.body, source, tracking_url=tracking_url,
                    )
                else:
                    raise RuntimeError("Unsupported provider.")
            else:
                if account.provider == "icloud":
                    provider_id = send_icloud(
                        account, list(draft.to_json or []), list(draft.cc_json or []),
                        list(draft.bcc_json or []), draft.subject, draft.body, None, draft.attachments_json or [], tracking_url=tracking_url,
                    )
                elif account.provider == "gmail":
                    provider_id = send_gmail(
                        db, account, list(draft.to_json or []), list(draft.cc_json or []),
                        list(draft.bcc_json or []), draft.subject, draft.body, None, draft.attachments_json or [], tracking_url=tracking_url,
                    )
                else:
                    raise RuntimeError("Unsupported provider.")
            if not provider_id or not str(provider_id).strip():
                raise RuntimeError("Provider did not return a message ID; tracking cannot be associated safely.")
        except Exception as exc:
            draft.status = "send_uncertain"
            db.commit()
            log.warning("Approved send draft %s has an uncertain provider result (%s); automatic retry disabled.",
                        draft.id, type(exc).__name__)
            return True

        # A tracking token is activated only after the provider returns a message ID.
        # This prevents a queued/failed/ambiguous send from appearing as a confirmed sent receipt.
        sent_at = datetime.now(timezone.utc)
        draft.status = "sent"
        draft.provider_sent_id = provider_id
        draft.sent_at = sent_at
        tracking.provider_message_id = provider_id
        tracking.enabled = True
        db.commit()
        log.info("Approved send draft %s was accepted by its provider.", draft.id)
        return True
    finally:
        db.close()


def recover_stale_jobs(stale_minutes: int = WORKER_LEASE_MINUTES + 5) -> int:
    """Requeue jobs left running when an ephemeral runner was interrupted."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)
    db = SessionLocal()
    try:
        rows = db.scalars(select(SyncJob).where(SyncJob.status == "running", SyncJob.updated_at < cutoff)).all()
        for item in rows:
            if (item.attempt_count or 0) >= MAX_SYNC_ATTEMPTS:
                item.status = "failed"
                item.details = "Sync stopped after repeated worker interruptions. Start a new manual sync to retry."
            else:
                item.status = "queued"
                item.available_at = datetime.now(timezone.utc)
                item.details = "Recovered after an interrupted background worker."
        count = len(rows)
        db.commit()
        return count
    finally:
        db.close()


def schedule_due_syncs() -> int:
    # Mailbox synchronisation only; AI review and notifications are deliberately disabled.
    db = SessionLocal()
    try:
        user_rows = db.execute(
            select(EmailAccount.user_id, UserSettings.sync_times, UserSettings.timezone)
            .join(UserSettings, UserSettings.user_id == EmailAccount.user_id, isouter=True)
            .where(EmailAccount.connection_status != "disconnected")
        ).all()
        grouped = {}
        for user_id, times, timezone_name in user_rows:
            grouped[user_id] = (
                times or [v.strip() for v in settings.auto_sync_times.split(",") if v.strip()],
                timezone_name or settings.timezone
            )
        queued = 0
        for user_id, (times, timezone_name) in grouped.items():
            try:
                now_local = datetime.now(ZoneInfo(timezone_name))
            except ZoneInfoNotFoundError:
                log.warning("Invalid timezone for user %s; using configured default.", user_id)
                now_local = datetime.now(ZoneInfo(settings.timezone))
            for slot_date, slot in due_sync_slot_occurrences(now_local, times):
                key = f"{user_id}:{slot_date}:{slot}"
                if db.scalar(select(ScheduleRun.id).where(ScheduleRun.run_key == key)):
                    continue
                db.add(ScheduleRun(run_key=key))
                accounts = db.scalars(select(EmailAccount).where(
                    EmailAccount.user_id == user_id,
                    EmailAccount.connection_status != "disconnected"
                )).all()
                for account in accounts:
                    db.add(SyncJob(user_id=user_id, account_id=account.id, status="queued",
                                   details=f"Scheduled mailbox sync ({slot} {timezone_name}; background email/attachment summaries enabled when Gemini is configured)."))
                    queued += 1
        db.commit()
        return queued
    finally:
        db.close()


def run_scheduled_batch(max_jobs: int = 100) -> int:
    """One-shot entry point for a cloud scheduler invocation."""
    init_db()
    lease_token = acquire_worker_lease()
    if not lease_token:
        log.info("Another mailbox worker execution holds the Neon lease; skipping this overlapping trigger.")
        return 0
    try:
        expired_replies = cleanup_expired_reply_drafts()
        uncertain_sends = recover_stale_sending_drafts()
        if uncertain_sends:
            log.warning("Recovered %s interrupted outgoing draft(s) as uncertain; manual review is required.", uncertain_sends)
        if expired_replies:
            log.info("Automatic reply-draft expiry cleanup removed %s row(s).", expired_replies)
        recovered = recover_stale_jobs()
        added = schedule_due_syncs()
        if recovered:
            log.warning("Recovered %s interrupted job(s).", recovered)
        if added:
            log.info("Queued %s scheduled sync job(s).", added)
        processed = 0
        while processed < max_jobs:
            did_send = run_send_once()
            did_sync = run_once()
            if not did_send and not did_sync:
                break
            processed += int(did_send) + int(did_sync)
        log.info("Background runner finished; processed %s mailbox/send job(s).", processed)
        return processed
    finally:
        release_worker_lease(lease_token)


def run_send_batch(max_jobs: int = 25) -> int:
    """Process approved outgoing drafts immediately, without waiting for mailbox polling."""
    init_db()
    processed = 0
    while processed < max_jobs:
        if not run_send_once():
            break
        processed += 1
    log.info("Immediate send worker finished; processed %s approved outgoing draft(s).", processed)
    return processed


def main() -> None:
    init_db()
    log.info("Worker running: mailbox sync and configured background email/attachment summaries enabled; proactive notifications disabled.")
    next_expiry_cleanup = 0.0
    next_send_recovery = 0.0
    while True:
        try:
            if time.monotonic() >= next_expiry_cleanup:
                cleanup_expired_reply_drafts()
                next_expiry_cleanup = time.monotonic() + 3600
            if time.monotonic() >= next_send_recovery:
                recover_stale_sending_drafts()
                next_send_recovery = time.monotonic() + 3600
            schedule_due_syncs()
            did_send = run_send_once()
            did_sync = run_once()
            if not did_send and not did_sync:
                time.sleep(15)
        except Exception:
            log.exception("Worker cycle error")
            time.sleep(15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scheduled-once", action="store_true",
                        help="Run the scheduler and drain queued mailbox jobs, then exit.")
    parser.add_argument("--send-once", action="store_true",
                        help="Immediately drain approved outgoing drafts without mailbox polling.")
    args = parser.parse_args()
    if args.send_once:
        run_send_batch()
    elif args.scheduled_once:
        run_scheduled_batch()
    else:
        main()
