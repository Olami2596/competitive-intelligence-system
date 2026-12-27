from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.intelligence.models import IntelligenceAnalysis

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Index,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class IntelligenceReport(Base):

    __tablename__ = "intelligence_reports"

    __table_args__ = (
        UniqueConstraint(
            "report_key",
            name="uq_intelligence_report_key",
        ),
        Index(
            "ix_intelligence_report_period",
            "period_start",
            "period_end",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Deterministic identifier prevents duplicate reports
    # for the same reporting period and timezone.
    report_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    report_type: Mapped[str] = mapped_column(
        String(30),
        default="weekly",
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # Both period timestamps represent UTC instants.
    # The report_timezone records the calendar timezone
    # used to determine the reporting boundaries.
    period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    report_timezone: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="generated",
        nullable=False,
    )

    executive_summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    content_markdown: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Stores report metrics and structured report information.
    metrics: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )

    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    analyses: Mapped[list["ReportAnalysis"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="ReportAnalysis.id",
    )

    deliveries: Mapped[list["ReportDelivery"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="ReportDelivery.id",
    )


class ReportAnalysis(Base):

    __tablename__ = "report_analyses"

    __table_args__ = (
        UniqueConstraint(
            "report_id",
            "analysis_id",
            name="uq_report_analysis",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    report_id: Mapped[int] = mapped_column(
        ForeignKey("intelligence_reports.id"),
        nullable=False,
        index=True,
    )

    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("intelligence_analyses.id"),
        nullable=False,
        index=True,
    )

    report: Mapped["IntelligenceReport"] = relationship(
        back_populates="analyses",
    )

    analysis: Mapped["IntelligenceAnalysis"] = relationship()


class ReportDelivery(Base):

    __tablename__ = "report_deliveries"

    __table_args__ = (
        UniqueConstraint(
            "report_id",
            "destination",
            name="uq_report_delivery_destination",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    report_id: Mapped[int] = mapped_column(
        ForeignKey("intelligence_reports.id"),
        nullable=False,
        index=True,
    )

    # Supported destinations: slack, notion.
    destination: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # pending, publishing, published, failed.
    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    external_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    external_url: Mapped[str | None] = mapped_column(
        String(2048),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    response_metadata: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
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

    report: Mapped["IntelligenceReport"] = relationship(
        back_populates="deliveries",
    )
