from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Resolve the project root directory.
BASE_DIR = Path(__file__).resolve().parents[2]

# Create the database directory if it doesn't exist.
DATABASE_DIR = BASE_DIR / "data"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

# SQLite database location.
DATABASE_URL = f"sqlite:///{DATABASE_DIR / 'competitive_intelligence.db'}"

# Create the database engine.
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)


# Enable foreign key constraints in SQLite.
@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Create database sessions.
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


def get_db():
    """
    Provides a database session and closes it after use.
    """

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
