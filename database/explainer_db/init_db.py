"""Create the database tables.

create_tables() is safe: it only adds missing tables and keeps all data.
The components call it on startup, so a new data folder works right away.

init_db() is a reset for development: it deletes all the data. Run it from
any folder with: python -m explainer_db.init_db
"""

from explainer_db.engine import engine
from explainer_db.models import Base
from explainer_db.paths import DB_PATH


def create_tables() -> None:
    """Create the tables that do not exist yet. Existing tables are kept.

    It does not change existing tables, so after a change to the ORM classes
    run init_db() to rebuild the database.
    """
    Base.metadata.create_all(engine)


def init_db() -> None:
    """Drop all the tables, with their data, and create them empty."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def main() -> None:
    """Create a clean database and say where it is."""
    init_db()
    print(f"Created a clean database at {DB_PATH}")


if __name__ == "__main__":
    main()
