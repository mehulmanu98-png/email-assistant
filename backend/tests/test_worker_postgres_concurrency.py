"""PostgreSQL-only concurrency coverage for the singleton worker lease.

CI supplies an isolated PostgreSQL service via TEST_POSTGRES_URL. Local runs
without that variable skip cleanly; the existing SQLite unit test remains.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
import os

import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.models import WorkerLease
import app.worker as worker


@pytest.fixture
def postgres_worker_sessions():
    url = os.getenv("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("TEST_POSTGRES_URL is required for PostgreSQL concurrency tests")

    engine = create_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True)
    WorkerLease.__table__.create(engine, checkfirst=True)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with factory() as db:
        db.execute(delete(WorkerLease).where(WorkerLease.lease_name == worker.WORKER_LEASE_NAME))
        db.commit()

    original = worker.SessionLocal
    worker.SessionLocal = factory
    try:
        yield factory
    finally:
        worker.SessionLocal = original
        with factory() as db:
            db.execute(delete(WorkerLease).where(WorkerLease.lease_name == worker.WORKER_LEASE_NAME))
            db.commit()
        engine.dispose()


def _race_acquire(barrier):
    barrier.wait(timeout=10)
    return worker.acquire_worker_lease()


def test_postgres_concurrent_first_acquire_has_exactly_one_winner(postgres_worker_sessions):
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _race_acquire(barrier), range(2)))

    winners = [token for token in results if token]
    assert len(winners) == 1

    # The losing caller and an unrelated stale token cannot clear the winner.
    assert worker.acquire_worker_lease() is None
    worker.release_worker_lease("not-the-owner")
    assert worker.acquire_worker_lease() is None
    worker.release_worker_lease(winners[0])

    # A clean release must allow a subsequent owner to acquire and release.
    third = worker.acquire_worker_lease()
    assert third
    worker.release_worker_lease(third)


def test_postgres_concurrent_expired_lease_reclaim_has_one_owner(postgres_worker_sessions):
    from app.worker import WORKER_LEASE_NAME

    with postgres_worker_sessions() as db:
        db.add(WorkerLease(
            lease_name=WORKER_LEASE_NAME,
            owner_token="expired-owner",
            lease_until=datetime.now(timezone.utc) - timedelta(seconds=1),
        ))
        db.commit()

    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _race_acquire(barrier), range(2)))

    winners = [token for token in results if token]
    assert len(winners) == 1

    # A stale owner must never release a lease reclaimed by another worker.
    worker.release_worker_lease("expired-owner")
    assert worker.acquire_worker_lease() is None
    worker.release_worker_lease(winners[0])

    replacement = worker.acquire_worker_lease()
    assert replacement
    worker.release_worker_lease(replacement)
