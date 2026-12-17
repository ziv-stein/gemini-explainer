"""End-to-end test: upload through the client, explain with Gemini, read the status."""

import os
import re
from pathlib import Path

import pytest
from explainer_client import ExplainerClient

DEMO_PRESENTATION = Path(__file__).resolve().parent / "demo.pptx"
EMAIL = "tester@example.com"
EXPECTED_SLIDE_NUMBERS = [1, 2, 4]
UID_PATTERN = re.compile(r"[0-9a-f]{32}")
# The Explainer checks for work every 10 seconds, and Gemini took over
# 2 minutes for this deck when it was busy.
DONE_TIMEOUT_SECONDS = 300

pytestmark = pytest.mark.skipif(
    not os.environ.get("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY is not set",
)


@pytest.mark.usefixtures("web_api", "explainer")
def test_uploaded_presentation_is_explained(client: ExplainerClient):
    """The demo deck goes through the whole system and comes back explained."""
    uid = client.upload(DEMO_PRESENTATION, email=EMAIL)
    assert UID_PATTERN.fullmatch(uid)
    # The Explainer may already have taken it, so only check that the server
    # knows the upload, not which status it has.
    assert client.status(uid).filename == DEMO_PRESENTATION.name

    status = client.wait_until_finished(uid, timeout=DONE_TIMEOUT_SECONDS)

    if status.is_failed():
        pytest.fail(f"The upload failed: {status.error}")
    assert status.is_done()
    assert status.finish_time is not None
    slide_numbers = [slide["slide_number"] for slide in status.explanation]
    assert slide_numbers == EXPECTED_SLIDE_NUMBERS
    assert all(slide["explanation"] for slide in status.explanation)
    assert client.latest_status(DEMO_PRESENTATION, EMAIL).uid == uid
