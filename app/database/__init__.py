from app.database.base import Base
from app.database.connection import engine, SessionLocal

# Import models so SQLAlchemy registers their tables.
from app.database.models import (
    Competitor,
    CrawlRun,
    CrawledPage,
    PageSnapshot,
    ContentChange,
)
