"""Create a clean database: drop all the tables and create them again.

Run it from any folder with: python -m explainer_db.init_db
"""

from explainer_db.engine import engine
from explainer_db.models import Base
from explainer_db.paths import DB_PATH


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
