"""Flask web API that receives presentation uploads and reports their status."""

import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from flask import Flask, jsonify, request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("GEMINI_EXPLAINER_DATA_DIR", PROJECT_ROOT))
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"

HOST = "127.0.0.1"
PORT = 5001

FILE_FIELD = "file"
ALLOWED_SUFFIX = ".pptx"
TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"
NAME_SEPARATOR = "_"
MAX_FILENAME_BYTES = 255
UID_PATTERN = re.compile(r"[0-9a-f]{32}")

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


create_data_folders()


def build_upload_name(name: UploadName) -> str:
    """Join the parts into the filename format of the contract."""
    timestamp_text = name.timestamp.strftime(TIMESTAMP_FORMAT)
    return NAME_SEPARATOR.join((timestamp_text, name.uid, name.original_name))


def parse_upload_name(filename: str) -> UploadName:
    """Split a filename from the uploads folder back into its three parts."""
    timestamp_text, uid, original_name = filename.split(NAME_SEPARATOR, 2)
    timestamp = datetime.strptime(timestamp_text, TIMESTAMP_FORMAT)
    return UploadName(timestamp.replace(tzinfo=timezone.utc), uid, original_name)


def is_valid_uid(uid: str) -> bool:
    """Return True if the UID is exactly 32 lowercase hex characters."""
    return UID_PATTERN.fullmatch(uid) is not None


def find_upload(uid: str) -> UploadName | None:
    """Return the parsed name of the upload with this UID, or None."""
    if not is_valid_uid(uid):
        return None
    pattern = f"*{NAME_SEPARATOR}{uid}{NAME_SEPARATOR}*"
    for path in UPLOADS_DIR.glob(pattern):
        name = parse_upload_name(path.name)
        if name.uid == uid:
            return name
    return None


def read_explanation(uid: str) -> list | None:
    """Return the content of the upload's output file, or None if missing."""
    output_path = OUTPUTS_DIR / f"{uid}.json"
    if not output_path.exists():
        return None
    return json.loads(output_path.read_text(encoding="utf-8"))


def is_presentation(filename: str) -> bool:
    """Return True if the filename has the PowerPoint suffix."""
    return Path(filename).suffix.lower() == ALLOWED_SUFFIX


def fits_file_system(filename: str) -> bool:
    """Return True if the filename fits the file system's length limit."""
    return len(filename.encode("utf-8")) <= MAX_FILENAME_BYTES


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
    upload_name = build_upload_name(name)
    if not fits_file_system(upload_name):
        return error_response("The file name is too long", 400)

    uploaded_file.save(UPLOADS_DIR / upload_name)
    return jsonify(uid=name.uid)


@app.get("/status/<uid>")
def status(uid: str):
    """Report whether an upload is done, pending or not found."""
    name = find_upload(uid)
    if name is None:
        not_found = {"filename": None, "timestamp": None, "explanation": None}
        return jsonify(status="not found", **not_found), 404

    explanation = read_explanation(uid)
    return jsonify(
        status="pending" if explanation is None else "done",
        filename=name.original_name,
        timestamp=name.timestamp.isoformat(),
        explanation=explanation,
    )


def main() -> None:
    """Start the web server."""
    app.run(host=HOST, port=PORT)


if __name__ == "__main__":
    main()
