"""Send uploads and status requests to the Gemini Explainer web API."""

from pathlib import Path

import requests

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
        """Upload a presentation and return its UID."""
        path = Path(path)
        with path.open("rb") as file:
            response = requests.post(
                f"{self.base_url}/upload",
                files={FILE_FIELD: (path.name, file)},
                timeout=self.timeout,
            )
        response.raise_for_status()
        return response.json()["uid"]

    def status(self, uid: str) -> Status:
        """Return the status of the upload with this UID."""
        response = requests.get(
            f"{self.base_url}/status/{uid}", timeout=self.timeout
        )
        response.raise_for_status()
        return Status.from_response(response.json())
