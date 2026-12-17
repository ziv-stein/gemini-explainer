"""The status of an upload, as returned by the web API.

The status names are part of the web API contract, so they are written here
again and not imported from the server's database package. The client is
for developers who have only the client, not the server's code.
"""

import warnings
from dataclasses import dataclass
from datetime import datetime

PENDING = "pending"  # Waiting for the Explainer.
PROCESSING = "processing"  # The Explainer is working on it.
DONE = "done"  # Explained. The explanation is in the status.
FAILED = "failed"  # The last attempt failed. The reason is in error.
FINISHED_STATUSES = (DONE, FAILED)


def parse_time(text: str | None) -> datetime | None:
    """Turn an ISO 8601 time from the server into a datetime, or keep None."""
    return None if text is None else datetime.fromisoformat(text)


@dataclass(frozen=True)
class Status:
    """The status of one upload.

    There is no "not found" status here: for an unknown upload the client
    raises UploadNotFoundError instead of returning a Status.
    """

    uid: str
    status: str
    filename: str
    upload_time: datetime
    finish_time: datetime | None
    error: str | None
    explanation: list[dict] | None

    @classmethod
    def from_response(cls, data: dict) -> "Status":
        """Build a Status from the JSON body of a status response."""
        return cls(
            uid=data["uid"],
            status=data["status"],
            filename=data["filename"],
            upload_time=parse_time(data["upload_time"]),
            finish_time=parse_time(data["finish_time"]),
            error=data["error"],
            explanation=data["explanation"],
        )

    @property
    def timestamp(self) -> datetime:
        """The old name of upload_time, kept so older code still works."""
        warnings.warn(
            "Status.timestamp is deprecated, use Status.upload_time",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.upload_time

    def is_pending(self) -> bool:
        """Return True if the upload is waiting for the Explainer."""
        return self.status == PENDING

    def is_processing(self) -> bool:
        """Return True if the Explainer is working on the upload now."""
        return self.status == PROCESSING

    def is_done(self) -> bool:
        """Return True if the upload has been explained."""
        return self.status == DONE

    def is_failed(self) -> bool:
        """Return True if the last attempt failed. See error for the reason.

        The server may still try a failed upload again later.
        """
        return self.status == FAILED

    def is_finished(self) -> bool:
        """Return True if there is no point in waiting: done or failed."""
        return self.status in FINISHED_STATUSES
