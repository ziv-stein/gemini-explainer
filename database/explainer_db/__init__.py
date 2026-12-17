"""Shared database of the Gemini Explainer.

Importing this package creates the engine, so the database is ready to use.
"""

from explainer_db.engine import engine, new_session
from explainer_db.models import (
    Base,
    Upload,
    UploadStatus,
    User,
    normalize_email,
)
from explainer_db.paths import (
    DATA_DIR,
    DB_PATH,
    OUTPUTS_DIR,
    UPLOADS_DIR,
    create_data_folders,
)
from explainer_db.utc_datetime import utc_now

__all__ = [
    "Base",
    "DATA_DIR",
    "DB_PATH",
    "OUTPUTS_DIR",
    "UPLOADS_DIR",
    "Upload",
    "UploadStatus",
    "User",
    "create_data_folders",
    "engine",
    "new_session",
    "normalize_email",
    "utc_now",
]
