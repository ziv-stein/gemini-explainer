"""Send uploads and status requests to the Gemini Explainer web API."""

import time
from pathlib import Path
from urllib.parse import quote

import requests

from explainer_client.errors import (
    ExplainerError,
    InvalidRequestError,
    ServerError,
    ServerUnreachableError,
    UploadNotFoundError,
    WaitTimeoutError,
)
from explainer_client.status import Status

DEFAULT_BASE_URL = "http://127.0.0.1:5001"
DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_WAIT_SECONDS = 300
DEFAULT_POLL_INTERVAL_SECONDS = 2
FILE_FIELD = "file"
EMAIL_FIELD = "email"
FILENAME_PARAMETER = "filename"


class ExplainerClient:
    """A client for one Gemini Explainer web API server.

    The client does not check emails or filenames itself. The server is the
    only place that decides what is valid, and the client raises
    InvalidRequestError with the server's reason.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        """Create a client for the server at base_url.

        timeout is the most seconds to wait for each request.
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def upload(self, path: str | Path, email: str | None = None) -> str:
        """Upload a presentation and return its UID.

        With an email, the upload belongs to that user, and its status can
        later be found with latest_status(). Without one it is anonymous,
        and only its UID finds it.
        Raises InvalidRequestError if the server rejects the file or email.
        """
        path = Path(path)
        data = {} if email is None else {EMAIL_FIELD: email}
        with path.open("rb") as file:
            response = self._send(
                "POST", "/upload", files={FILE_FIELD: (path.name, file)}, data=data
            )
        raise_for_error(response)
        return response.json()["uid"]

    def status(self, uid: str) -> Status:
        """Return the status of the upload with this UID.

        Raises UploadNotFoundError if there is no such upload, and
        InvalidRequestError if the UID is not valid.
        """
        # Quoted, so a UID with "/" or "?" cannot change the address.
        response = self._send("GET", f"/status/{quote(uid, safe='')}")
        return read_status(response, f"No upload with UID {uid!r}")

    def latest_status(self, filename: str | Path, email: str) -> Status:
        """Return the status of the user's latest upload with this filename.

        filename may be the same path that was uploaded. Only its name is
        sent, because the server keeps only the name.
        Raises UploadNotFoundError if the user has no upload with this name.
        """
        name = Path(filename).name
        # requests encodes the values, so spaces, "&", "+" and Hebrew are safe.
        params = {FILENAME_PARAMETER: name, EMAIL_FIELD: email}
        response = self._send("GET", "/status", params=params)
        return read_status(response, f"No upload named {name!r} for {email!r}")

    def wait_until_finished(
        self,
        uid: str,
        timeout: float = DEFAULT_WAIT_SECONDS,
        poll_interval: float = DEFAULT_POLL_INTERVAL_SECONDS,
    ) -> Status:
        """Check the status again and again until the upload is done or failed.

        Returns the final Status. Raises WaitTimeoutError, with the last
        status, if the upload did not finish within timeout seconds.
        """
        deadline = time.monotonic() + timeout
        status = self.status(uid)
        while not status.is_finished():
            time_left = deadline - time.monotonic()
            if time_left <= 0:
                raise WaitTimeoutError(
                    f"Upload {uid} is still {status.status} after {timeout} seconds",
                    status,
                )
            time.sleep(min(poll_interval, time_left))
            status = self.status(uid)
        return status

    def _send(self, method: str, path: str, **kwargs) -> requests.Response:
        """Send one request, turning network problems into a clear error."""
        try:
            return requests.request(
                method, f"{self.base_url}{path}", timeout=self.timeout, **kwargs
            )
        except requests.Timeout as error:
            raise ServerUnreachableError(
                f"No answer from {self.base_url} within {self.timeout} seconds"
            ) from error
        except requests.ConnectionError as error:
            raise ServerUnreachableError(
                f"Cannot connect to {self.base_url}. Is the server running?"
            ) from error


def read_status(response: requests.Response, not_found_message: str) -> Status:
    """Return the Status in a status response, or raise the matching error."""
    if response.status_code == 404:
        raise UploadNotFoundError(not_found_message)
    raise_for_error(response)
    return Status.from_response(response.json())


def raise_for_error(response: requests.Response) -> None:
    """Raise the error that matches a failed response, with the server's reason."""
    if response.ok:
        return
    try:
        message = response.json().get("error") or response.reason
    except ValueError:
        message = response.reason
    message = f"HTTP {response.status_code}: {message}"
    if response.status_code == 400:
        raise InvalidRequestError(message)
    if response.status_code >= 500:
        raise ServerError(message)
    raise ExplainerError(message)
