"""Locations of the shared data: uploads, outputs and the database file.

The data folder is the project root by default. Set GEMINI_EXPLAINER_DATA_DIR
to use another folder, for example a temporary one in the tests. The database
moves with the other data, so a test never writes to the real database.

The project root is found from this file's location, so every component gets
the same paths from any working directory. This works only because the
package is installed in editable mode (pip install -e), which keeps this file
inside the project.
"""

import os
from pathlib import Path

DATA_DIR_VARIABLE = "GEMINI_EXPLAINER_DATA_DIR"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get(DATA_DIR_VARIABLE, str(PROJECT_ROOT))).resolve()
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"
DB_DIR = DATA_DIR / "db"
DB_PATH = DB_DIR / "explainer.sqlite3"

if not (PROJECT_ROOT / "database" / "pyproject.toml").is_file():
    raise RuntimeError(
        f"explainer_db is not inside the project ({PROJECT_ROOT}). "
        "Install it with: pip install -e ./database"
    )


def create_data_folders() -> None:
    """Create the uploads, outputs and database folders if they are missing."""
    for folder in (UPLOADS_DIR, OUTPUTS_DIR, DB_DIR):
        folder.mkdir(parents=True, exist_ok=True)
