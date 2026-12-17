"""Flask web API that receives presentation uploads and reports their status.

All the data about uploads is in the shared database. The disk holds only the
uploaded presentations and the finished explanations.

Each request opens its own database session and closes it at the end. One
session shared by all requests would not work: Flask answers requests in
parallel threads, and a session must not be used by two threads at once.
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

from explainer_db import (
    Upload,
    UploadStatus,
    User,
    create_tables,
    new_session,
    normalize_email,
)
from flask import Flask, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from werkzeug.datastructures import FileStorage

HOST = "127.0.0.1"
PORT = 5001

FILE_FIELD = "file"
EMAIL_FIELD = "email"
FILENAME_PARAMETER = "filename"
ALLOWED_SUFFIX = ".pptx"

# The keys of every status response, also when the upload is not found.
STATUS_KEYS = (
    "uid",
    "status",
    "filename",
    "upload_time",
    "finish_time",
    "error",
    "explanation",
)

app = Flask(__name__)

# A new data folder has an empty database. Existing data is kept.
create_tables()


class BadInputError(Exception):
    """The request is missing data, or has data in the wrong format."""


@app.errorhandler(BadInputError)
def handle_bad_input(error: BadInputError):
    """Answer a bad request with 400 and the reason, instead of a crash."""
    return error_response(str(error), 400)


def error_response(message: str, status_code: int):
    """Return a JSON error body together with its HTTP status code."""
    return jsonify(error=message), status_code


def parse_email(text: str | None) -> str | None:
    """Return the email in its normal form, or None if none was given.

    An empty field counts as no email, like an empty box in a web form.
    """
    if text is None or not text.strip():
        return None
    try:
        return normalize_email(text)
    except ValueError as error:
        raise BadInputError(str(error)) from error


def parse_uid(text: str) -> uuid.UUID:
    """Return the UID in the text, or raise BadInputError if it is not one."""
    try:
        return uuid.UUID(text)
    except ValueError as error:
        raise BadInputError(f"Not a valid UID: {text!r}") from error


def is_presentation(filename: str) -> bool:
    """Return True if the filename has the PowerPoint suffix."""
    return Path(filename).suffix.lower() == ALLOWED_SUFFIX


def find_user(session: Session, email: str) -> User | None:
    """Return the user with this (normalized) email, or None."""
    return session.scalars(select(User).where(User.email == email)).one_or_none()


def get_or_create_user_id(email: str) -> int:
    """Return the ID of the user with this email, creating the user if needed.

    Two uploads with the same new email may arrive at the same moment. Both
    try to create the user, and the unique email lets only one of them
    succeed. The other one then finds the user that was just created.
    """
    with new_session() as session:
        user = find_user(session, email)
        if user is None:
            session.add(User(email=email))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
            user = find_user(session, email)
        return user.id


def save_upload(new_upload: Upload, uploaded_file: FileStorage) -> None:
    """Save the presentation file, and then the upload in the database.

    The file comes first. The Explainer finds its work in the database, so it
    can never see an upload whose file is not complete. If anything fails on
    the way, the file is deleted, so no file stays without an upload.
    """
    path = new_upload.upload_path
    try:
        uploaded_file.save(path)
        with new_session() as session:
            session.add(new_upload)
            session.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise


@app.post("/upload")
def upload():
    """Save an uploaded presentation, with an optional email, and return its UID."""
    uploaded_file = request.files.get(FILE_FIELD)
    if uploaded_file is None or not uploaded_file.filename:
        raise BadInputError(f"No file in the '{FILE_FIELD}' field")

    original_name = Path(uploaded_file.filename).name
    if not is_presentation(original_name):
        raise BadInputError(f"Only {ALLOWED_SUFFIX} files are accepted")

    email = parse_email(request.form.get(EMAIL_FIELD))
    try:
        new_upload = Upload(filename=original_name)
    except ValueError as error:
        raise BadInputError(str(error)) from error
    # Kept now: after the session closes, the saved object cannot be read.
    uid = new_upload.uid

    if email is not None:
        new_upload.user_id = get_or_create_user_id(email)
    save_upload(new_upload, uploaded_file)
    return jsonify(uid=uid.hex)


def find_by_uid(session: Session, uid: uuid.UUID) -> Upload | None:
    """Return the upload with this UID, or None."""
    return session.scalars(select(Upload).where(Upload.uid == uid)).one_or_none()


def find_latest(session: Session, filename: str, email: str) -> Upload | None:
    """Return the user's latest upload with this filename, or None.

    The ID breaks a tie between two uploads with the same upload time,
    because IDs grow in the order the uploads were saved.
    """
    query = (
        select(Upload)
        .join(Upload.user)
        .where(User.email == email, Upload.filename == filename)
        .order_by(Upload.upload_time.desc(), Upload.id.desc())
        .limit(1)
    )
    return session.scalars(query).first()


def find_requested_upload(session: Session, uid_text: str | None) -> Upload | None:
    """Find the upload the request asks for: by UID, or by filename and email.

    Raises BadInputError if the request does not ask in exactly one way.
    """
    filename = request.args.get(FILENAME_PARAMETER)
    email_text = request.args.get(EMAIL_FIELD)
    if uid_text is not None:
        if filename is not None or email_text is not None:
            raise BadInputError("Send a UID, or a filename and an email, not both")
        return find_by_uid(session, parse_uid(uid_text))

    email = parse_email(email_text)
    if not filename or email is None:
        raise BadInputError(
            "Send a UID in the path (/status/<uid>), "
            f"or both '{FILENAME_PARAMETER}' and '{EMAIL_FIELD}' parameters"
        )
    return find_latest(session, filename, email)


def to_iso(time: datetime | None) -> str | None:
    """Return the time in ISO 8601 format, or None if there is no time."""
    return None if time is None else time.isoformat()


def read_explanation(found: Upload) -> list | None:
    """Return the content of the upload's output file, or None if missing."""
    if not found.output_path.exists():
        return None
    return json.loads(found.output_path.read_text(encoding="utf-8"))


def status_response(found: Upload):
    """Describe the upload, with its explanation if it is done."""
    explanation = None
    if found.status == UploadStatus.DONE:
        explanation = read_explanation(found)
        if explanation is None:
            # The database and the disk disagree. This is a bug on the server
            # side, not a mistake in the request.
            app.logger.error("Upload %s is done but has no output file", found.uid.hex)
            return error_response("The explanation of this upload is missing", 500)

    return jsonify(
        uid=found.uid.hex,
        status=found.status.value,
        filename=found.filename,
        upload_time=to_iso(found.upload_time),
        finish_time=to_iso(found.finish_time),
        error=found.error_message,
        explanation=explanation,
    )


@app.get("/status")
@app.get("/status/<uid>")
def status(uid: str | None = None):
    """Report the status of an upload, found by UID or by filename and email."""
    with new_session() as session:
        found = find_requested_upload(session, uid)
        if found is None:
            not_found = dict.fromkeys(STATUS_KEYS)
            not_found["status"] = "not found"
            return jsonify(not_found), 404
        return status_response(found)


def main() -> None:
    """Start the web server."""
    app.run(host=HOST, port=PORT)


if __name__ == "__main__":
    main()
