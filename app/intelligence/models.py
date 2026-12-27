from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class IntelligenceAnalysis(Base):

    __tablename__ = "intelligence_analyses"

    __table_args__ = (
        UniqueConstraint(
            "content_change_id",
            name="uq_intelligence_change",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    content_change_id: Mapped[int] = mapped_column(
        ForeignKey("content_changes.id"),
        nullable=False,
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
    )

    provider: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    model: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    input_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    prompt_version: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    overall_significance: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    prompt_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    completion_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    findings: Mapped[list["IntelligenceFinding"]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="IntelligenceFinding.id",
    )


class IntelligenceFinding(Base):

    __tablename__ = "intelligence_findings"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("intelligence_analyses.id"),
        nullable=False,
        index=True,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(180),
        nullable=False,
    )

    factual_statement: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    evidence: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    source_url: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    inference: Mapped[str] = mapped_column(
        Text,
        default="",
        nullable=False,
    )

    business_implication: Mapped[str] = mapped_column(
        Text,
        default="",
        nullable=False,
    )

    recommended_action: Mapped[str] = mapped_column(
        Text,
        default="",
        nullable=False,
    )

    confidence: Mapped[float] = mapped_column(
        Float,
        nullable=False,
    )

    priority: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    analysis: Mapped["IntelligenceAnalysis"] = relationship(
        back_populates="findings",
    )
