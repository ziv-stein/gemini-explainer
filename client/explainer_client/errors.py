"""Exceptions raised by the Gemini Explainer client.

Catch ExplainerError for any of them, or a subclass for one kind of problem.
"""


class ExplainerError(Exception):
    """Base class for every error the client raises."""


class InvalidRequestError(ExplainerError):
    """The server rejected the request (HTTP 400): a wrong file type, an
    invalid email or UID, or missing data. The message says what is wrong."""


class UploadNotFoundError(ExplainerError):
    """The server has no such upload: no upload with the UID, or no upload
    with the filename for the email."""


class ServerError(ExplainerError):
    """Something went wrong on the server (HTTP 5xx). Trying later may help."""


class ServerUnreachableError(ExplainerError):
    """The server could not be reached, or did not answer in time."""


class WaitTimeoutError(ExplainerError, TimeoutError):
    """The upload did not finish in the time that was given.

    last_status is the status from the last check.
    """

    def __init__(self, message: str, last_status) -> None:
        super().__init__(message)
        self.last_status = last_status
