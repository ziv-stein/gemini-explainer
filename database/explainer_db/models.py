"""ORM classes for the two tables: users and their uploads.

Only generic SQLAlchemy types (Integer, String, ...) are used, not types of
one database (like VARCHAR or sqlite.DATETIME), so the classes work on any
database.
"""

import enum
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from explainer_db.paths import OUTPUTS_DIR, UPLOADS_DIR
from explainer_db.utc_datetime import UtcDateTime, utc_now

MAX_EMAIL_LENGTH = 254  # The longest address the email standard allows.
MAX_FILENAME_LENGTH = 255
UPLOAD_SUFFIX = ".pptx"
OUTPUT_SUFFIX = ".json"


# ORM classes describe data, so they have few methods.
# pylint: disable=too-few-public-methods


class Base(DeclarativeBase):
    """The base class of all the ORM classes."""


class UploadStatus(enum.StrEnum):
    """Where an upload is, from the moment it arrives until it is finished."""

    PENDING = "pending"  # Saved by the Web API, waiting for the Explainer.
    PROCESSING = "processing"  # The Explainer is working on it.
    DONE = "done"  # Explained. The output file exists.
    FAILED = "failed"  # The Explainer gave up. See error_message.


FINISHED_STATUSES = (UploadStatus.DONE, UploadStatus.FAILED)


def status_values(status_enum: type[UploadStatus]) -> list[str]:
    """Save the values ("done") in the database, not the names ("DONE")."""
    return [status.value for status in status_enum]


def finish_time_rule() -> str:
    """SQL rule: an upload has a finish time exactly when it is finished."""
    finished = ", ".join(f"'{status.value}'" for status in FINISHED_STATUSES)
    return f"(status IN ({finished})) = (finish_time IS NOT NULL)"


class User(Base):
    """A person who uploads presentations, known by their email address."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email <> ''", name="email_not_empty"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(
        String(MAX_EMAIL_LENGTH), unique=True, nullable=False
    )

    # Deleting a user deletes their uploads. cascade="all" does it in Python
    # for uploads already loaded in the session. passive_deletes=True leaves
    # the rest to the database (ondelete="CASCADE" below), instead of loading
    # every upload just to delete it. There is no "delete-orphan", because an
    # upload without a user is a valid anonymous upload.
    uploads: Mapped[list["Upload"]] = relationship(
        back_populates="user",
        cascade="all",
        passive_deletes=True,
        order_by="Upload.upload_time",
    )

    def __repr__(self) -> str:
        return f"User(id={self.id}, email={self.email!r})"


class Upload(Base):
    """A presentation that was uploaded, and where it is in processing."""

    __tablename__ = "uploads"
    __table_args__ = (
        CheckConstraint(finish_time_rule(), name="finish_time_matches_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uid: Mapped[uuid.UUID] = mapped_column(
        Uuid, unique=True, nullable=False, default=uuid.uuid4
    )
    filename: Mapped[str] = mapped_column(String(MAX_FILENAME_LENGTH), nullable=False)
    upload_time: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utc_now
    )
    finish_time: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # A CHECK constraint in the database, and a check in Python when saving,
    # reject any status that is not in UploadStatus, for example "dnoe".
    status: Mapped[UploadStatus] = mapped_column(
        Enum(
            UploadStatus,
            name="upload_status",
            values_callable=status_values,
            create_constraint=True,
            validate_strings=True,
        ),
        nullable=False,
        default=UploadStatus.PENDING,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Empty for an anonymous upload.
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )

    user: Mapped["User | None"] = relationship(back_populates="uploads")

    def __repr__(self) -> str:
        return (
            f"Upload(id={self.id}, uid={self.uid}, filename={self.filename!r}, "
            f"status={self.status}, user_id={self.user_id})"
        )

    @property
    def upload_path(self) -> Path:
        """The path of the uploaded presentation in the uploads folder."""
        return UPLOADS_DIR / f"{self.uid.hex}{UPLOAD_SUFFIX}"

    @property
    def output_path(self) -> Path:
        """The path of the explanation file in the outputs folder."""
        return OUTPUTS_DIR / f"{self.uid.hex}{OUTPUT_SUFFIX}"

    @property
    def is_finished(self) -> bool:
        """True if processing ended, with success or with failure."""
        return self.status in FINISHED_STATUSES

    @property
    def processing_time(self) -> timedelta | None:
        """How long it took from the upload until it finished, if it did."""
        if self.finish_time is None:
            return None
        return self.finish_time - self.upload_time

    def start_processing(self) -> None:
        """Mark that the Explainer started working on this upload."""
        self.status = UploadStatus.PROCESSING

    def mark_done(self) -> None:
        """Mark that the explanation was saved, and when."""
        self.status = UploadStatus.DONE
        self.finish_time = utc_now()
        self.error_message = None

    def mark_failed(self, error_message: str) -> None:
        """Mark that processing failed, when, and why."""
        self.status = UploadStatus.FAILED
        self.finish_time = utc_now()
        self.error_message = error_message
