"""Explainer service: explain every new upload and save the result by UID."""

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_DIR = PROJECT_ROOT / "uploads"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

POLL_INTERVAL_SECONDS = 10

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


def find_new_uploads() -> list[Upload]:
    """Return the uploads that have no result file yet, oldest first.

    Filenames start with the timestamp, so sorting by name sorts by time.
    """
    new_uploads = []
    for path in sorted(UPLOADS_DIR.iterdir()):
        upload = parse_upload(path) if path.is_file() else None
        if upload is not None and not get_output_path(upload.uid).exists():
            new_uploads.append(upload)
    return new_uploads


def main() -> None:
    """Prepare the shared folders and start the explainer service."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    create_data_folders()
    logger.info("Watching %s every %d seconds", UPLOADS_DIR, POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
