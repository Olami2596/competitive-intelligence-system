from datetime import datetime

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload

from app.database.models import (
    Competitor,
    CrawlRun,
    ContentChange,
    CrawledPage,
)
from app.intelligence.models import IntelligenceAnalysis
from app.reporting.models import (
    IntelligenceReport,
    ReportAnalysis,
)


def get_completed_analyses(
    db: Session,
    period_start: datetime,
    period_end: datetime,
):
    statement = (
        select(
            IntelligenceAnalysis,
            ContentChange,
            CrawledPage,
            Competitor,
        )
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
            IntelligenceAnalysis.status == "completed",
            IntelligenceAnalysis.analyzed_at >= period_start,
            IntelligenceAnalysis.analyzed_at < period_end,
        )
        .order_by(IntelligenceAnalysis.analyzed_at.asc())
    )

    return db.execute(statement).all()


def get_crawl_coverage(
    db: Session,
    period_start: datetime,
    period_end: datetime,
) -> dict:
    total_competitors = db.scalar(select(func.count(Competitor.id))) or 0

    crawl_statement = (
        select(CrawlRun, Competitor.name)
        .join(
            Competitor,
            CrawlRun.competitor_id == Competitor.id,
        )
        .where(
            CrawlRun.started_at >= period_start,
            CrawlRun.started_at < period_end,
        )
        .order_by(CrawlRun.started_at.asc())
    )

    crawl_rows = db.execute(crawl_statement).all()

    crawled_competitors = {competitor_name for _, competitor_name in crawl_rows}

    runs_with_failures = sum(
        1
        for crawl_run, _ in crawl_rows
        if crawl_run.failure_count > 0
        or str(crawl_run.status).lower() in {"failed", "error"}
    )

    return {
        "configured_competitors": total_competitors,
        "competitors_crawled": len(crawled_competitors),
        "competitor_names_crawled": sorted(crawled_competitors),
        "crawl_runs": len(crawl_rows),
        "crawl_runs_with_failures": runs_with_failures,
        "pages_crawled": sum(crawl_run.pages_crawled for crawl_run, _ in crawl_rows),
    }


def get_report_by_key(
    db: Session,
    report_key: str,
) -> IntelligenceReport | None:
    statement = select(IntelligenceReport).where(
        IntelligenceReport.report_key == report_key
    )

    return db.scalar(statement)


def get_report_by_id(
    db: Session,
    report_id: int,
) -> IntelligenceReport | None:
    statement = (
        select(IntelligenceReport)
        .where(IntelligenceReport.id == report_id)
        .options(
            selectinload(IntelligenceReport.analyses),
            selectinload(IntelligenceReport.deliveries),
        )
    )

    return db.scalar(statement)


def list_reports(
    db: Session,
    limit: int = 20,
) -> list[IntelligenceReport]:
    statement = (
        select(IntelligenceReport)
        .order_by(IntelligenceReport.generated_at.desc())
        .limit(limit)
    )

    return list(db.scalars(statement).all())


def save_report(
    db: Session,
    report: IntelligenceReport,
    analysis_ids: list[int],
) -> IntelligenceReport:
    db.add(report)
    db.flush()

    for analysis_id in analysis_ids:
        db.add(
            ReportAnalysis(
                report_id=report.id,
                analysis_id=analysis_id,
            )
        )

    db.commit()
    db.refresh(report)

    return report
