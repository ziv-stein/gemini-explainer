"""Connect to the SQLite database file when this module is imported."""

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session

from explainer_db.paths import DB_PATH, create_data_folders

create_data_folders()

# URL.create, so that spaces or special characters in the path are kept as is.
engine = create_engine(URL.create("sqlite", database=str(DB_PATH)))



@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Turn on foreign key checks for every new connection.

    SQLite does not check foreign keys by default, so without this a database
    level ON DELETE CASCADE would do nothing.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def new_session() -> Session:
    """Open a new session. Use it in a with block, so it is always closed:

        with new_session() as session:
            ...
    """
    return Session(engine)
