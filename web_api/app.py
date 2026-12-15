"""Flask web API that receives presentation uploads and reports their status."""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from flask import Flask, jsonify, request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_DIR = PROJECT_ROOT / "uploads"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

HOST = "127.0.0.1"
PORT = 5001

FILE_FIELD = "file"
ALLOWED_SUFFIX = ".pptx"
TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"
NAME_SEPARATOR = "_"

app = Flask(__name__)


class UploadName(NamedTuple):
    """The three parts of an upload's filename in the uploads folder."""

    timestamp: datetime
    uid: str
    original_name: str


def create_data_folders() -> None:
    """Create the shared uploads and outputs folders if they are missing."""
    for folder in (UPLOADS_DIR, OUTPUTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def build_upload_name(name: UploadName) -> str:
    """Join the parts into the filename format of the contract."""
    timestamp_text = name.timestamp.strftime(TIMESTAMP_FORMAT)
    return NAME_SEPARATOR.join((timestamp_text, name.uid, name.original_name))


def is_presentation(filename: str) -> bool:
    """Return True if the filename has the PowerPoint suffix."""
    return Path(filename).suffix.lower() == ALLOWED_SUFFIX


def error_response(message: str, status_code: int):
    """Return a JSON error body together with its HTTP status code."""
    return jsonify(error=message), status_code


@app.post("/upload")
def upload():
    """Save an uploaded presentation and return its new UID."""
    uploaded_file = request.files.get(FILE_FIELD)
    if uploaded_file is None or not uploaded_file.filename:
        return error_response(f"No file in the '{FILE_FIELD}' field", 400)

    original_name = Path(uploaded_file.filename).name
    if not is_presentation(original_name):
        return error_response(f"Only {ALLOWED_SUFFIX} files are accepted", 400)

    name = UploadName(datetime.now(timezone.utc), uuid.uuid4().hex, original_name)
    uploaded_file.save(UPLOADS_DIR / build_upload_name(name))
    return jsonify(uid=name.uid)


def main() -> None:
    """Prepare the shared folders and start the web server."""
    create_data_folders()
    app.run(host=HOST, port=PORT)


if __name__ == "__main__":
    main()
