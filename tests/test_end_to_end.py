"""End-to-end test: upload through the client, explain with Gemini, read the status."""

import os
import re
import time
from pathlib import Path

import pytest
from explainer_client import ExplainerClient, Status

DEMO_PRESENTATION = Path(__file__).resolve().parent / "demo.pptx"
EXPECTED_SLIDE_NUMBERS = [1, 2, 4]
UID_PATTERN = re.compile(r"[0-9a-f]{32}")
POLL_INTERVAL_SECONDS = 2
# Worst case: 5 s minimum upload age + 10 s scan interval + Gemini, which
# took over 2 minutes for this deck when it was busy.
DONE_TIMEOUT_SECONDS = 300

pytestmark = pytest.mark.skipif(
    not os.environ.get("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY is not set",
)


def wait_until_done(client: ExplainerClient, uid: str) -> Status:
    """Ask for the status again and again until it is done, or fail."""
    deadline = time.monotonic() + DONE_TIMEOUT_SECONDS
    status = client.status(uid)
    while not status.is_done():
        if time.monotonic() > deadline:
            pytest.fail(f"Upload {uid} not done after {DONE_TIMEOUT_SECONDS} seconds")
        time.sleep(POLL_INTERVAL_SECONDS)
        status = client.status(uid)
    return status


@pytest.mark.usefixtures("web_api", "explainer")
def test_uploaded_presentation_is_explained(client: ExplainerClient):
    """The demo deck goes through the whole system and comes back explained."""
    uid = client.upload(DEMO_PRESENTATION)
    assert UID_PATTERN.fullmatch(uid)
    assert client.status(uid).is_pending()

    status = wait_until_done(client, uid)

    assert status.filename == DEMO_PRESENTATION.name
    slide_numbers = [slide["slide_number"] for slide in status.explanation]
    assert slide_numbers == EXPECTED_SLIDE_NUMBERS
    assert all(slide["explanation"] for slide in status.explanation)
