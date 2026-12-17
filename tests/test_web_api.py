"""Tests of the Web API alone, through the client.

No Explainer runs, so uploads stay pending and Gemini is not needed.
"""

from pathlib import Path

import pytest
import requests
from explainer_client import ExplainerClient, InvalidRequestError, UploadNotFoundError

DEMO_PRESENTATION = Path(__file__).resolve().parent / "demo.pptx"

pytestmark = pytest.mark.usefixtures("web_api")


def test_anonymous_upload_is_pending(client: ExplainerClient):
    """An upload without an email is saved and waits for the Explainer."""
    uid = client.upload(DEMO_PRESENTATION)
    status = client.status(uid)
    assert status.uid == uid
    assert status.filename == DEMO_PRESENTATION.name
    assert status.is_pending()
    assert status.finish_time is None
    assert status.explanation is None


def test_latest_status_finds_the_users_latest_upload(client: ExplainerClient):
    """Filename and email find the newest upload of that user, not of others."""
    first = client.upload(DEMO_PRESENTATION, email="a@example.com")
    client.upload(DEMO_PRESENTATION, email="b@example.com")
    latest = client.upload(DEMO_PRESENTATION, email="a@example.com")
    assert latest != first
    assert client.latest_status(DEMO_PRESENTATION, "a@example.com").uid == latest


def test_email_case_does_not_matter(client: ExplainerClient):
    """The same email in other letter case is the same user."""
    uid = client.upload(DEMO_PRESENTATION, email="Ziv@Example.com")
    assert client.latest_status(DEMO_PRESENTATION, "ziv@EXAMPLE.com").uid == uid


def test_special_characters_in_filename_and_email(client: ExplainerClient, tmp_path):
    """Hebrew, a space, "&" in the filename and "+" in the email survive the URL."""
    path = tmp_path / "מצגת & notes.pptx"
    path.write_bytes(DEMO_PRESENTATION.read_bytes())
    uid = client.upload(path, email="ziv+test@example.com")
    status = client.latest_status(path, "ziv+test@example.com")
    assert status.uid == uid
    assert status.filename == path.name


def test_unknown_upload_is_not_found(client: ExplainerClient):
    """A valid UID or user that does not exist is "not found", not an error."""
    with pytest.raises(UploadNotFoundError):
        client.status("0" * 32)
    with pytest.raises(UploadNotFoundError):
        client.latest_status(DEMO_PRESENTATION, "nobody@example.com")


def test_bad_input_is_rejected(client: ExplainerClient, tmp_path):
    """Wrong input gets 400 with a reason, never a server error."""
    text_file = tmp_path / "notes.txt"
    text_file.write_text("not a presentation", encoding="utf-8")
    with pytest.raises(InvalidRequestError):
        client.upload(text_file)
    with pytest.raises(InvalidRequestError):
        client.upload(DEMO_PRESENTATION, email="x" * 300)
    with pytest.raises(InvalidRequestError):
        client.status("not-a-uid")


@pytest.mark.parametrize(
    "query",
    [
        "/status",
        "/status?email=a@example.com",
        "/status?filename=demo.pptx",
        f"/status/{'0' * 32}?email=a@example.com",
    ],
)
def test_status_needs_a_uid_or_a_filename_and_email(client: ExplainerClient, query):
    """Status requests that ask in no way, or in two ways, get 400."""
    response = requests.get(client.base_url + query, timeout=client.timeout)
    assert response.status_code == 400
