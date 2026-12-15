"""Explainer service: explain every new upload and save the result by UID."""

import asyncio
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from google import genai

from slide_explainer import explain_slides
from json_writer import build_results, save_results
from pptx_parser import extract_slide_texts

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("GEMINI_EXPLAINER_DATA_DIR", PROJECT_ROOT))
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"

POLL_INTERVAL_SECONDS = 10
MIN_UPLOAD_AGE_SECONDS = 5
RETRY_AFTER_SECONDS = 5 * 60

TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"
NAME_SEPARATOR = "_"
UID_PATTERN = re.compile(r"[0-9a-f]{32}")

logger = logging.getLogger("explainer")


class Upload(NamedTuple):
    """An upload in the uploads folder, with the parts of its filename."""

    path: Path
    uid: str
    original_name: str


def create_data_folders() -> None:
    """Create the shared uploads and outputs folders if they are missing."""
    for folder in (UPLOADS_DIR, OUTPUTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def is_timestamp(text: str) -> bool:
    """Return True if the text is a timestamp in the filename format."""
    try:
        datetime.strptime(text, TIMESTAMP_FORMAT)
    except ValueError:
        return False
    return True


def parse_upload(path: Path) -> Upload | None:
    """Split an upload's filename into its parts, or return None if it does
    not follow the contract (for example .DS_Store)."""
    parts = path.name.split(NAME_SEPARATOR, 2)
    if len(parts) != 3:
        return None
    timestamp_text, uid, original_name = parts
    if not is_timestamp(timestamp_text) or not UID_PATTERN.fullmatch(uid):
        return None
    return Upload(path, uid, original_name)


def get_output_path(uid: str) -> Path:
    """Return the path of the result file for an upload."""
    return OUTPUTS_DIR / f"{uid}.json"


def is_still_being_written(path: Path) -> bool:
    """Return True if the file changed too recently to be complete."""
    return time.time() - path.stat().st_mtime < MIN_UPLOAD_AGE_SECONDS


def is_waiting_for_retry(uid: str, failed_at: dict[str, float]) -> bool:
    """Return True if the upload failed less than RETRY_AFTER_SECONDS ago."""
    return uid in failed_at and time.monotonic() - failed_at[uid] < RETRY_AFTER_SECONDS


def find_new_uploads(failed_at: dict[str, float]) -> list[Upload]:
    """Return the uploads that have no result file and are not waiting for
    a retry, oldest first.

    Filenames start with the timestamp, so sorting by name sorts by time.
    """
    new_uploads = []
    for path in sorted(UPLOADS_DIR.iterdir()):
        upload = parse_upload(path) if path.is_file() else None
        if upload is None or is_waiting_for_retry(upload.uid, failed_at):
            continue
        if get_output_path(upload.uid).exists() or is_still_being_written(path):
            continue
        new_uploads.append(upload)
    return new_uploads


async def explain_upload(client: genai.Client, upload: Upload) -> int:
    """Explain one upload, save the result and return the number of slides."""
    slides = extract_slide_texts(str(upload.path))
    explanations = await explain_slides(client, slides)
    save_results(build_results(slides, explanations), get_output_path(upload.uid))
    return len(slides)


async def process_upload(client: genai.Client, upload: Upload) -> bool:
    """Explain one upload, log what happened and return True on success."""
    logger.info("Processing %s (%s)", upload.uid, upload.original_name)
    start = time.monotonic()
    try:
        slide_count = await explain_upload(client, upload)
    # Any library may fail on a bad file. One failure must not stop the loop.
    except Exception as error:  # pylint: disable=broad-exception-caught
        logger.error(
            "Failed %s (%s): %s: %s. Will retry in %d minutes.",
            upload.uid,
            upload.original_name,
            type(error).__name__,
            error,
            RETRY_AFTER_SECONDS // 60,
        )
        return False
    logger.info(
        "Done %s: %d slides in %.1f seconds, saved to %s",
        upload.uid,
        slide_count,
        time.monotonic() - start,
        get_output_path(upload.uid).relative_to(DATA_DIR),
    )
    return True


async def run_forever(client: genai.Client) -> None:
    """Explain new uploads, then sleep, again and again.

    A failed upload is tried again after RETRY_AFTER_SECONDS, because the
    failure may be temporary (network, Gemini busy).
    """
    failed_at: dict[str, float] = {}
    while True:
        for upload in find_new_uploads(failed_at):
            if await process_upload(client, upload):
                failed_at.pop(upload.uid, None)
            else:
                failed_at[upload.uid] = time.monotonic()
        await asyncio.sleep(POLL_INTERVAL_SECONDS)


def main() -> None:
    """Prepare the shared folders and run the explainer service."""
    # Libraries log every HTTP request at INFO. Show only their warnings,
    # and the explainer's own INFO messages.
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s"
    )
    logger.setLevel(logging.INFO)
    create_data_folders()
    client = genai.Client()
    logger.info("Watching %s every %d seconds", UPLOADS_DIR, POLL_INTERVAL_SECONDS)
    try:
        asyncio.run(run_forever(client))
    except KeyboardInterrupt:
        logger.info("Stopped")


if __name__ == "__main__":
    main()
