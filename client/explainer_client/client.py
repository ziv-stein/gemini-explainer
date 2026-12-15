"""Send uploads and status requests to the Gemini Explainer web API."""

from pathlib import Path

import requests

from explainer_client.errors import (
    ExplainerError,
    ServerUnreachableError,
    UploadNotFoundError,
)
from explainer_client.status import Status

DEFAULT_BASE_URL = "http://127.0.0.1:5001"
DEFAULT_TIMEOUT_SECONDS = 10
FILE_FIELD = "file"


class ExplainerClient:
    """A client for one Gemini Explainer web API server."""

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

    def upload(self, path: str | Path) -> str:
        """Upload a presentation and return its UID.

        Raises ExplainerError if the server rejects the file.
        """
        path = Path(path)
        with path.open("rb") as file:
            response = self._send(
                "POST", "/upload", files={FILE_FIELD: (path.name, file)}
            )
        raise_for_error(response)
        return response.json()["uid"]

    def status(self, uid: str) -> Status:
        """Return the status of the upload with this UID.

        Raises UploadNotFoundError if the server has no such upload.
        """
        response = self._send("GET", f"/status/{uid}")
        if response.status_code == 404:
            raise UploadNotFoundError(f"No upload with UID {uid!r}")
        raise_for_error(response)
        return Status.from_response(response.json())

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


def raise_for_error(response: requests.Response) -> None:
    """Raise ExplainerError with the server's message if the request failed."""
    if response.ok:
        return
    try:
        message = response.json().get("error") or response.reason
    except ValueError:
        message = response.reason
    raise ExplainerError(f"HTTP {response.status_code}: {message}")
