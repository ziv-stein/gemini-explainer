"""Exceptions raised by the Gemini Explainer client."""


class ExplainerError(Exception):
    """Base class for every error the client raises."""


class UploadNotFoundError(ExplainerError):
    """The server has no upload with the given UID."""


class ServerUnreachableError(ExplainerError):
    """The server could not be reached, or did not answer in time."""
