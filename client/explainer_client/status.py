"""The status of an upload, as returned by the web API."""

from dataclasses import dataclass
from datetime import datetime

DONE = "done"
PENDING = "pending"


@dataclass(frozen=True)
class Status:
    """The status of one upload.

    There is no "not found" status here: for an unknown UID the client
    raises UploadNotFoundError instead of returning a Status.
    """

    status: str
    filename: str
    timestamp: datetime
    explanation: list[dict] | None

    @classmethod
    def from_response(cls, data: dict) -> "Status":
        """Build a Status from the JSON body of a status response."""
        return cls(
            status=data["status"],
            filename=data["filename"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            explanation=data["explanation"],
        )

    def is_done(self) -> bool:
        """Return True if the upload has been explained."""
        return self.status == DONE

    def is_pending(self) -> bool:
        """Return True if the upload is still waiting to be explained."""
        return self.status == PENDING
