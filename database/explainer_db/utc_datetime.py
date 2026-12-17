"""A datetime column that always gives back the time zone it was saved with.

SQLite has no time zone type. SQLAlchemy saves an aware datetime as text
without its offset, and reads it back as a naive datetime. This type saves
every time in UTC and marks it as UTC again when it is read.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator


def utc_now() -> datetime:
    """Return the current time in UTC, with its time zone."""
    return datetime.now(timezone.utc)


# TypeDecorator already handles literal values through the DateTime it wraps,
# and its long class tree comes from SQLAlchemy, not from this code.
# pylint: disable-next=abstract-method,too-many-ancestors
class UtcDateTime(TypeDecorator[datetime]):
    """A DateTime that accepts only aware datetimes and returns UTC ones."""

    impl = DateTime
    cache_ok = True

    @property
    def python_type(self) -> type[datetime]:
        """The Python type of the values in this column."""
        return datetime

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        """Convert the time to UTC before it is saved."""
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError(f"Datetime without a time zone: {value}")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        """Mark a time read from the database as UTC."""
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)
