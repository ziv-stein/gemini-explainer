"""Tests of the shared database package, inside the test process.

conftest.py points explainer_db at a temporary folder, so the real database
is never touched. Each test starts with empty tables.
"""

from datetime import datetime, timedelta, timezone

import pytest
from explainer_db import Upload, UploadStatus, User, init_db, new_session
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, StatementError


@pytest.fixture(name="session")
def fixture_session():
    """A session on a clean database."""
    init_db()
    with new_session() as session:
        yield session


def count_uploads(session) -> int:
    """Return how many uploads are in the database."""
    return session.scalar(select(func.count(Upload.id)))


def test_email_is_normalized_and_unique(session):
    """The same email in another form is the same user, and cannot be added twice."""
    session.add(User(email=" Ziv@Example.com "))
    session.commit()
    assert session.scalars(select(User.email)).one() == "ziv@example.com"
    session.add(User(email="ziv@example.com"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_invalid_values_are_rejected():
    """Empty or too long values are rejected before they reach the database."""
    with pytest.raises(ValueError):
        User(email="  ")
    with pytest.raises(ValueError):
        User(email="x" * 300)
    with pytest.raises(ValueError):
        Upload(filename="x" * 300)


def test_status_typo_is_rejected(session):
    """Only the statuses in UploadStatus can be saved."""
    upload = Upload(filename="a.pptx")
    session.add(upload)
    session.commit()
    upload.status = "dnoe"
    with pytest.raises(StatementError):
        session.commit()


def test_done_needs_a_finish_time(session):
    """The database rejects a finished status without a finish time."""
    session.add(Upload(filename="a.pptx"))
    session.commit()
    with pytest.raises(IntegrityError):
        session.execute(text("UPDATE uploads SET status = 'done'"))


def test_deleting_a_user_deletes_only_their_uploads(session):
    """The user's uploads go with the user. Anonymous uploads stay."""
    user = User(email="a@example.com", uploads=[Upload(filename="1.pptx")])
    session.add_all([user, Upload(filename="anonymous.pptx")])
    session.commit()
    session.delete(user)
    session.commit()
    assert session.scalars(select(Upload.filename)).all() == ["anonymous.pptx"]


def test_database_cascade_works_without_the_orm(session):
    """Deleting a user in plain SQL also deletes the uploads (foreign keys on)."""
    session.add(User(email="a@example.com", uploads=[Upload(filename="1.pptx")]))
    session.commit()
    session.execute(text("DELETE FROM users"))
    session.commit()
    assert count_uploads(session) == 0


def test_new_upload_has_its_uid_and_paths_before_saving():
    """The Web API needs the UID to save the file, before the upload is saved."""
    upload = Upload(filename="a.pptx")
    assert upload.status == UploadStatus.PENDING
    assert upload.upload_path.name == f"{upload.uid.hex}.pptx"
    assert upload.output_path.name == f"{upload.uid.hex}.json"


def test_time_comes_back_as_the_same_moment_in_utc(session):
    """A time with any time zone is read back as the same moment, in UTC."""
    jerusalem_time = datetime(2026, 12, 17, 18, 30, tzinfo=timezone(timedelta(hours=2)))
    session.add(Upload(filename="a.pptx", upload_time=jerusalem_time))
    session.commit()
    session.expire_all()
    saved = session.scalars(select(Upload)).one().upload_time
    assert saved == jerusalem_time
    assert saved.tzinfo == timezone.utc


def test_failed_upload_can_be_tried_again(session):
    """Starting a failed upload clears its finish time and counts the attempt."""
    upload = Upload(filename="a.pptx")
    upload.start_processing()
    upload.mark_failed("ValueError: boom")
    session.add(upload)
    session.commit()
    upload.start_processing()
    session.commit()
    assert upload.status == UploadStatus.PROCESSING
    assert upload.finish_time is None
    assert upload.attempts == 2
    assert upload.error_message == "ValueError: boom"


def test_done_upload_cannot_start_again():
    """A done upload is never processed again."""
    upload = Upload(filename="a.pptx")
    upload.start_processing()
    upload.mark_done()
    with pytest.raises(ValueError):
        upload.start_processing()
