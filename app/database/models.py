from datetime import datetime, timezone

from sqlalchemy import (
    String,
    Integer,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
    Boolean
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now():
    return datetime.now(timezone.utc)


# =========================================================
# 1. COMPETITOR
# =========================================================


class Competitor(Base):

    __tablename__ = "competitors"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    base_url: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    # Relationships

    crawl_runs: Mapped[list["CrawlRun"]] = relationship(
        back_populates="competitor",
        cascade="all, delete-orphan",
    )

    pages: Mapped[list["CrawledPage"]] = relationship(
        back_populates="competitor",
        cascade="all, delete-orphan",
    )


# =========================================================
# 2. CRAWL RUN
# =========================================================


class CrawlRun(Base):

    __tablename__ = "crawl_runs"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    competitor_id: Mapped[int] = mapped_column(
        ForeignKey("competitors.id"),
        nullable=False,
        index=True,
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="running",
        nullable=False,
    )

    pages_crawled: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    failure_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    competitor: Mapped["Competitor"] = relationship(
        back_populates="crawl_runs",
    )

    snapshots: Mapped[list["PageSnapshot"]] = relationship(
        back_populates="crawl_run",
    )

    changes: Mapped[list["ContentChange"]] = relationship(
        back_populates="crawl_run",
    )

    # Discovery metadata

    discovered_urls: Mapped[list] = mapped_column(
        JSON,
        default=list,
        server_default="[]",
        nullable=False,
    )

    sitemap_urls: Mapped[list] = mapped_column(
        JSON,
        default=list,
        server_default="[]",
        nullable=False,
    )

    discovery_complete: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="0",
        nullable=False,
    )

    pages_limit_reached: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="0",
        nullable=False,
    )

    new_pages: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    modified_pages: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    unchanged_pages: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    potentially_removed_pages: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )


# =========================================================
# 3. CRAWLED PAGE
# =========================================================


class CrawledPage(Base):

    __tablename__ = "crawled_pages"

    __table_args__ = (
        UniqueConstraint(
            "competitor_id",
            "url",
            name="uq_competitor_page_url",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    competitor_id: Mapped[int] = mapped_column(
        ForeignKey("competitors.id"),
        nullable=False,
        index=True,
    )

    url: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        default=True,
        nullable=False,
    )

    competitor: Mapped["Competitor"] = relationship(
        back_populates="pages",
    )

    snapshots: Mapped[list["PageSnapshot"]] = relationship(
        back_populates="page",
        cascade="all, delete-orphan",
        order_by="PageSnapshot.captured_at",
    )

    changes: Mapped[list["ContentChange"]] = relationship(
        back_populates="page",
    )


# =========================================================
# 4. PAGE SNAPSHOT
# =========================================================


class PageSnapshot(Base):

    __tablename__ = "snapshots"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    page_id: Mapped[int] = mapped_column(
        ForeignKey("crawled_pages.id"),
        nullable=False,
        index=True,
    )

    crawl_run_id: Mapped[int] = mapped_column(
        ForeignKey("crawl_runs.id"),
        nullable=False,
        index=True,
    )

    title: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    headings: Mapped[list] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        default="",
        nullable=False,
    )

    keywords_found: Mapped[list] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    status_code: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    page: Mapped["CrawledPage"] = relationship(
        back_populates="snapshots",
    )

    crawl_run: Mapped["CrawlRun"] = relationship(
        back_populates="snapshots",
    )


# =========================================================
# 5. CONTENT CHANGE
# =========================================================


class ContentChange(Base):

    __tablename__ = "content_changes"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    page_id: Mapped[int] = mapped_column(
        ForeignKey("crawled_pages.id"),
        nullable=False,
        index=True,
    )

    crawl_run_id: Mapped[int] = mapped_column(
        ForeignKey("crawl_runs.id"),
        nullable=False,
        index=True,
    )

    previous_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("snapshots.id"),
        nullable=True,
    )

    current_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("snapshots.id"),
        nullable=True,
    )

    change_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    details: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    page: Mapped["CrawledPage"] = relationship(
        back_populates="changes",
    )

    crawl_run: Mapped["CrawlRun"] = relationship(
        back_populates="changes",
    )
