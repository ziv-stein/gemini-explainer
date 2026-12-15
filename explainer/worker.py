"""Explainer service: explain every new upload and save the result by UID."""

import logging
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_DIR = PROJECT_ROOT / "uploads"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

POLL_INTERVAL_SECONDS = 10

logger = logging.getLogger("explainer")


def create_data_folders() -> None:
    """Create the shared uploads and outputs folders if they are missing."""
    for folder in (UPLOADS_DIR, OUTPUTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def main() -> None:
    """Prepare the shared folders and start the explainer service."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    create_data_folders()
    logger.info("Watching %s every %d seconds", UPLOADS_DIR, POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
