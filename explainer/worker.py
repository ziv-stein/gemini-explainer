"""Explainer service: explain the uploads that wait in the database.

The database says what to do, and every step is written back to it:
1. Claim the oldest upload that is waiting, and mark it processing.
2. Explain it with Gemini and save the result file. This takes minutes, so
   no database session is open meanwhile.
3. Mark it done, or failed with the reason.
Each step uses its own short session, so the Web API can keep saving new
uploads while a presentation is being explained.
"""

import asyncio
import logging
import time
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple

from explainer_db import (
    DB_PATH,
    Upload,
    UploadStatus,
    create_tables,
    new_session,
    utc_now,
)
from google import genai
from sqlalchemy import Select, and_, or_, select

from json_writer import build_results, save_results
from pptx_parser import extract_slide_texts
from slide_explainer import explain_slides

POLL_INTERVAL_SECONDS = 10
# A failure may be temporary (network, Gemini busy), so a failed upload is
# tried again after a while. A broken file fails every time, so not forever.
RETRY_AFTER = timedelta(minutes=5)
MAX_ATTEMPTS = 3
INTERRUPTED_MESSAGE = "Interrupted: the Explainer stopped while processing it"

logger = logging.getLogger("explainer")


class Job(NamedTuple):
    """The details of the upload being explained.

    A copy of the values, so they can be used after the session is closed.
    """

    upload_id: int
    uid: str
    filename: str
    user_id: int | None
    attempt: int
    upload_path: Path
    output_path: Path

    @classmethod
    def from_upload(cls, upload: Upload) -> "Job":
        """Copy the details of an upload while its session is open."""
        return cls(
            upload_id=upload.id,
            uid=upload.uid.hex,
            filename=upload.filename,
            user_id=upload.user_id,
            attempt=upload.attempts,
            upload_path=upload.upload_path,
            output_path=upload.output_path,
        )


def next_upload_query() -> Select[tuple[Upload]]:
    """Return a query for the oldest upload that should be explained now.

    That is a pending upload, or a failed one that failed at least
    RETRY_AFTER ago and still has attempts left. The database does the
    filtering and sorting, so only one row is read, however many there are.
    """
    ready_to_retry = and_(
        Upload.status == UploadStatus.FAILED,
        Upload.finish_time <= utc_now() - RETRY_AFTER,
        Upload.attempts < MAX_ATTEMPTS,
    )
    return (
        select(Upload)
        .where(or_(Upload.status == UploadStatus.PENDING, ready_to_retry))
        .order_by(Upload.upload_time, Upload.id)
        .limit(1)
    )


def claim_next_upload() -> Job | None:
    """Mark the next upload as processing and return it, or None if none.

    The status is saved right away, so whoever checks the status sees that
    the work has started.
    """
    with new_session() as session:
        upload = session.scalars(next_upload_query()).first()
        if upload is None:
            return None
        upload.start_processing()
        job = Job.from_upload(upload)
        session.commit()
        return job


def mark_done(job: Job) -> None:
    """Save in the database that the upload was explained."""
    with new_session() as session:
        session.get_one(Upload, job.upload_id).mark_done()
        session.commit()


def mark_failed(job: Job, error_message: str) -> None:
    """Save in the database that the upload failed, and why."""
    with new_session() as session:
        session.get_one(Upload, job.upload_id).mark_failed(error_message)
        session.commit()


def recover_interrupted_uploads() -> None:
    """Handle uploads left processing when the Explainer last stopped.

    Nothing works on them now, so without this they would stay processing
    forever. Each one goes back in line, unless it used all its attempts.
    Run it only at startup, and only with one Explainer running.
    """
    with new_session() as session:
        query = select(Upload).where(Upload.status == UploadStatus.PROCESSING)
        for upload in session.scalars(query):
            if upload.attempts >= MAX_ATTEMPTS:
                upload.mark_failed(INTERRUPTED_MESSAGE)
                action = "gave up on it"
            else:
                upload.return_to_pending(INTERRUPTED_MESSAGE)
                action = "it will be tried again"
            logger.warning(
                "Upload %s was interrupted on attempt %d of %d, %s",
                upload.uid.hex,
                upload.attempts,
                MAX_ATTEMPTS,
                action,
            )
        session.commit()


async def explain_upload(client: genai.Client, job: Job) -> int:
    """Explain one upload, save the result and return the number of slides."""
    if not job.upload_path.exists():
        # Only the file name: the message is shown to users, the path is not.
        raise FileNotFoundError(f"The uploaded file is missing: {job.upload_path.name}")
    slides = extract_slide_texts(str(job.upload_path))
    explanations = await explain_slides(client, slides)
    # The file is saved before the status, so an upload marked done always
    # has its result file.
    save_results(build_results(slides, explanations), job.output_path)
    return len(slides)


async def process_upload(client: genai.Client, job: Job) -> None:
    """Explain one upload, and save and log how it went."""
    logger.info(
        "Processing %s (%r, user %s), attempt %d of %d",
        job.uid,
        job.filename,
        job.user_id if job.user_id is not None else "anonymous",
        job.attempt,
        MAX_ATTEMPTS,
    )
    start = time.monotonic()
    try:
        slide_count = await explain_upload(client, job)
    # Any library may fail on a bad file. One failure must not stop the loop.
    except Exception as error:  # pylint: disable=broad-exception-caught
        mark_failed(job, f"{type(error).__name__}: {error}")
        if job.attempt < MAX_ATTEMPTS:
            next_step = f"will retry after {RETRY_AFTER}"
        else:
            next_step = "no attempts left"
        # The full traceback goes to the log, for the developer.
        logger.error("Failed %s, %s", job.uid, next_step, exc_info=error)
        return
    mark_done(job)
    logger.info(
        "Done %s: %d slides in %.1f seconds",
        job.uid,
        slide_count,
        time.monotonic() - start,
    )


async def run_forever(client: genai.Client) -> None:
    """Explain the next upload. If there is none, sleep. Again and again."""
    while True:
        job = claim_next_upload()
        if job is None:
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
        else:
            await process_upload(client, job)


def main() -> None:
    """Recover from the last run, then run the explainer service."""
    # Libraries log every HTTP request at INFO. Show only their warnings,
    # and the explainer's own INFO messages.
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s"
    )
    logger.setLevel(logging.INFO)
    client = genai.Client()
    create_tables()
    recover_interrupted_uploads()
    logger.info("Checking %s every %d seconds", DB_PATH, POLL_INTERVAL_SECONDS)
    try:
        asyncio.run(run_forever(client))
    except KeyboardInterrupt:
        logger.info("Stopped")


if __name__ == "__main__":
    main()
