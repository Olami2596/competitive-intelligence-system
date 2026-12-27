import hashlib
import json

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased, selectinload

from app.database.models import (
    Competitor,
    ContentChange,
    CrawledPage,
    PageSnapshot,
)

from app.intelligence.models import (
    IntelligenceAnalysis,
    IntelligenceFinding,
)


def utc_now():
    return datetime.now(timezone.utc)


def build_fallback_input_hash(
    competitor_name: str,
    url: str,
    change_type: str,
    snapshot: PageSnapshot | None,
) -> str:
    """
    Create a deterministic hash even when preprocessing rejects
    a page before it can produce a PreparedAnalysisInput.
    """
    payload = {
        "competitor": competitor_name,
        "url": url,
        "change_type": change_type,
        "snapshot_id": getattr(snapshot, "id", None),
        "content_hash": getattr(snapshot, "content_hash", None),
        "title": getattr(snapshot, "title", None),
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
    )

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def get_analysis_candidates(
    db,
    competitor_name: str | None = None,
    limit: int = 20,
):
    """
    Retrieve new and modified content changes that have a
    current snapshot and have not been successfully analysed.

    Failed analyses are eligible for retry.
    Completed and skipped analyses are not repeated.
    Potentially removed pages are excluded.
    """
    PreviousSnapshot = aliased(PageSnapshot)

    statement = (
        select(
            ContentChange,
            CrawledPage,
            Competitor,
            PageSnapshot,
            PreviousSnapshot,
        )
        .join(
            CrawledPage,
            ContentChange.page_id == CrawledPage.id,
        )
        .join(
            Competitor,
            CrawledPage.competitor_id == Competitor.id,
        )
        .join(
            PageSnapshot,
            ContentChange.current_snapshot_id == PageSnapshot.id,
        )
        .outerjoin(
            PreviousSnapshot,
            ContentChange.previous_snapshot_id == PreviousSnapshot.id,
        )
        .outerjoin(
            IntelligenceAnalysis,
            IntelligenceAnalysis.content_change_id == ContentChange.id,
        )
        .where(
            ContentChange.change_type.in_(["new", "modified"]),
            ContentChange.current_snapshot_id.is_not(None),
            or_(
                IntelligenceAnalysis.id.is_(None),
                IntelligenceAnalysis.status == "failed",
            ),
        )
        .order_by(ContentChange.detected_at.asc())
        .limit(max(1, min(limit, 200)))
    )

    if competitor_name:
        statement = statement.where(
            func.lower(Competitor.name) == competitor_name.strip().lower()
        )

    rows = db.execute(statement).all()

    candidates = []

    for (
        change,
        page,
        competitor,
        current_snapshot,
        previous_snapshot,
    ) in rows:
        candidates.append(
            {
                "change": change,
                "page": page,
                "competitor": competitor,
                "current_snapshot": current_snapshot,
                "previous_snapshot": previous_snapshot,
            }
        )

    return candidates


def save_analysis(
    db,
    content_change_id: int,
    input_hash: str,
    prompt_version: str,
    status: str,
    provider: str | None = None,
    model: str | None = None,
    summary: str | None = None,
    overall_significance: str | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    error_message: str | None = None,
    extraction=None,
) -> IntelligenceAnalysis:
    """
    Create or update the single analysis record associated
    with a content change.

    Retrying a failed analysis updates the existing record
    instead of creating a duplicate.
    """
    if status not in {"completed", "failed", "skipped"}:
        raise ValueError(f"Unsupported analysis status: {status}")

    analysis = db.scalar(
        select(IntelligenceAnalysis).where(
            IntelligenceAnalysis.content_change_id == content_change_id
        )
    )

    if analysis is None:
        analysis = IntelligenceAnalysis(
            content_change_id=content_change_id,
            input_hash=input_hash,
            prompt_version=prompt_version,
            status=status,
        )

        db.add(analysis)
        db.flush()

    # Remove findings from an earlier failed attempt before retrying.
    analysis.findings.clear()

    analysis.input_hash = input_hash
    analysis.prompt_version = prompt_version
    analysis.status = status
    analysis.provider = provider
    analysis.model = model
    analysis.summary = summary
    analysis.overall_significance = overall_significance
    analysis.prompt_tokens = prompt_tokens
    analysis.completion_tokens = completion_tokens
    analysis.error_message = error_message[:4000] if error_message else None
    analysis.analyzed_at = utc_now()

    if extraction is not None:
        for finding in extraction.findings:
            analysis.findings.append(
                IntelligenceFinding(
                    category=finding.category,
                    title=finding.title,
                    factual_statement=finding.factual_statement,
                    evidence=finding.evidence,
                    source_url=_get_source_url(
                        db,
                        content_change_id,
                    ),
                    inference=finding.inference,
                    business_implication=finding.business_implication,
                    recommended_action=finding.recommended_action,
                    confidence=finding.confidence,
                    priority=finding.priority,
                )
            )

    try:
        db.commit()
        db.refresh(analysis)
        return analysis

    except Exception:
        db.rollback()
        raise


def _get_source_url(db, content_change_id: int) -> str:
    """Resolve the original page URL for a finding."""
    statement = (
        select(CrawledPage.url)
        .join(
            ContentChange,
            ContentChange.page_id == CrawledPage.id,
        )
        .where(ContentChange.id == content_change_id)
    )

    url = db.scalar(statement)

    if not url:
        raise ValueError("Could not resolve the source URL for this analysis.")

    return url


def get_analysis_by_id(
    db,
    analysis_id: int,
) -> IntelligenceAnalysis | None:
    """Retrieve one analysis with its findings."""
    statement = (
        select(IntelligenceAnalysis)
        .options(selectinload(IntelligenceAnalysis.findings))
        .where(IntelligenceAnalysis.id == analysis_id)
    )

    return db.scalar(statement)


def get_competitor_analyses(
    db,
    competitor_name: str,
    limit: int = 50,
):
    """Retrieve completed intelligence analyses for a competitor."""
    statement = (
        select(IntelligenceAnalysis)
        .join(
            ContentChange,
            IntelligenceAnalysis.content_change_id == ContentChange.id,
        )
        .join(
            CrawledPage,
            ContentChange.page_id == CrawledPage.id,
        )
        .join(
            Competitor,
            CrawledPage.competitor_id == Competitor.id,
        )
        .options(selectinload(IntelligenceAnalysis.findings))
        .where(
            func.lower(Competitor.name) == competitor_name.strip().lower(),
            IntelligenceAnalysis.status == "completed",
        )
        .order_by(IntelligenceAnalysis.analyzed_at.desc())
        .limit(max(1, min(limit, 200)))
    )

    return db.scalars(statement).unique().all()
