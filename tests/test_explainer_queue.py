"""Tests of how the Explainer chooses its next upload. Gemini is not needed.

conftest.py points explainer_db at a temporary folder, so the real database
is never touched.
"""

from datetime import timedelta

import pytest
from explainer_db import Upload, UploadStatus, init_db, new_session, utc_now
from worker import MAX_ATTEMPTS, RETRY_AFTER, claim_next_upload, recover_interrupted_uploads


@pytest.fixture(autouse=True)
def clean_database():
    """Start every test with empty tables."""
    init_db()


def add_upload(**columns) -> int:
    """Save an upload with these column values and return its ID."""
    with new_session() as session:
        upload = Upload(filename="a.pptx", **columns)
        session.add(upload)
        session.commit()
        return upload.id


def add_failed_upload(failed_ago: timedelta, attempts: int) -> int:
    """Save an upload that failed this long ago, after this many attempts."""
    return add_upload(
        status=UploadStatus.FAILED,
        finish_time=utc_now() - failed_ago,
        attempts=attempts,
        error_message="ValueError: boom",
    )


def state_of(upload_id: int) -> tuple[UploadStatus, int]:
    """Return the status and the number of attempts of an upload."""
    with new_session() as session:
        upload = session.get_one(Upload, upload_id)
        return upload.status, upload.attempts


def test_oldest_pending_upload_is_claimed_first():
    """The oldest upload is taken first, and marked processing right away."""
    now = utc_now()
    add_upload(upload_time=now)
    older = add_upload(upload_time=now - timedelta(minutes=1))
    job = claim_next_upload()
    assert job.upload_id == older
    assert job.attempt == 1
    assert state_of(older) == (UploadStatus.PROCESSING, 1)


def test_nothing_to_claim():
    """With no uploads waiting, there is no job."""
    assert claim_next_upload() is None


def test_failed_upload_waits_before_retry():
    """A failure that is too recent is not tried again yet."""
    add_failed_upload(failed_ago=RETRY_AFTER / 2, attempts=1)
    assert claim_next_upload() is None


def test_failed_upload_is_retried_after_the_wait():
    """After the wait, a failed upload with attempts left is tried again."""
    upload_id = add_failed_upload(failed_ago=RETRY_AFTER * 2, attempts=1)
    job = claim_next_upload()
    assert job.upload_id == upload_id
    assert job.attempt == 2


def test_no_retry_after_the_last_attempt():
    """An upload that used all its attempts stays failed."""
    add_failed_upload(failed_ago=RETRY_AFTER * 2, attempts=MAX_ATTEMPTS)
    assert claim_next_upload() is None


def test_interrupted_upload_goes_back_in_line():
    """An upload left processing is pending again, and the attempt counts."""
    upload_id = add_upload()
    claim_next_upload()
    recover_interrupted_uploads()
    assert state_of(upload_id) == (UploadStatus.PENDING, 1)
    assert claim_next_upload().attempt == 2


def test_interrupted_upload_without_attempts_left_fails():
    """An interrupted upload that used all its attempts is marked failed."""
    upload_id = add_upload(status=UploadStatus.PROCESSING, attempts=MAX_ATTEMPTS)
    recover_interrupted_uploads()
    assert state_of(upload_id) == (UploadStatus.FAILED, MAX_ATTEMPTS)
