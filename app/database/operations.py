import json

from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload

from app.crawler.models import (
    CompetitorConfig,
    CrawlResult,
    CrawledPage as CrawledPageData,
)

from app.database.models import (
    Competitor,
    CrawlRun,
    CrawledPage,
    PageSnapshot,
    ContentChange,
)

from app.database.hashing import generate_content_hash


def normalize_url(url: str) -> str:
    """
    Normalize URLs for consistent comparisons.
    """

    parsed = urlsplit(url.strip())

    path = parsed.path.rstrip("/") or "/"

    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            parsed.query,
            "",
        )
    )


def get_or_create_competitor(
    db: Session,
    competitor_config: CompetitorConfig,
) -> Competitor:

    competitor = db.scalar(
        select(Competitor).where(
            func.lower(Competitor.name) == competitor_config.name.casefold()
        )
    )

    if competitor is None:

        competitor = Competitor(
            name=competitor_config.name,
            base_url=str(competitor_config.base_url),
        )

        db.add(competitor)
        db.flush()

    else:

        competitor.base_url = str(competitor_config.base_url)

    return competitor


def create_crawl_run(
    db: Session,
    competitor_id: int,
    crawl_result: CrawlResult,
) -> CrawlRun:

    crawl_run = CrawlRun(
        competitor_id=competitor_id,
        started_at=crawl_result.started_at,
        completed_at=None,
        status="running",
        pages_crawled=0,
        failure_count=0,
        discovered_urls=crawl_result.discovered_urls,
        sitemap_urls=crawl_result.sitemap_urls,
        discovery_complete=crawl_result.discovery_complete,
        pages_limit_reached=crawl_result.pages_limit_reached,
    )

    db.add(crawl_run)
    db.flush()

    return crawl_run


def get_latest_snapshot(
    db: Session,
    page_id: int,
) -> PageSnapshot | None:

    return db.scalar(
        select(PageSnapshot)
        .where(PageSnapshot.page_id == page_id)
        .order_by(
            PageSnapshot.captured_at.desc(),
            PageSnapshot.id.desc(),
        )
        .limit(1)
    )


def save_crawled_page(
    db: Session,
    competitor_id: int,
    page_data: CrawledPageData,
) -> CrawledPage:

    page = db.scalar(
        select(CrawledPage).where(
            CrawledPage.competitor_id == competitor_id,
            CrawledPage.url == page_data.url,
        )
    )

    if page is None:

        page = CrawledPage(
            competitor_id=competitor_id,
            url=page_data.url,
            category=page_data.category,
            first_seen_at=page_data.crawled_at,
            last_seen_at=page_data.crawled_at,
            is_active=True,
        )

        db.add(page)
        db.flush()

    else:

        page.category = page_data.category
        page.last_seen_at = page_data.crawled_at
        page.is_active = True

    return page


def save_page_snapshot(
    db: Session,
    page_id: int,
    crawl_run_id: int,
    page_data: CrawledPageData,
) -> PageSnapshot:

    snapshot = PageSnapshot(
        page_id=page_id,
        crawl_run_id=crawl_run_id,
        title=page_data.title,
        description=page_data.description,
        headings=page_data.headings,
        content=page_data.content,
        keywords_found=page_data.keywords_found,
        content_hash=generate_content_hash(page_data),
        status_code=page_data.status_code,
        captured_at=page_data.crawled_at,
    )

    db.add(snapshot)
    db.flush()

    return snapshot


def get_previous_complete_crawl(
    db: Session,
    competitor_id: int,
    current_run_id: int,
) -> CrawlRun | None:

    return db.scalar(
        select(CrawlRun)
        .where(
            CrawlRun.competitor_id == competitor_id,
            CrawlRun.id != current_run_id,
            CrawlRun.discovery_complete.is_(True),
            CrawlRun.completed_at.is_not(None),
        )
        .order_by(
            CrawlRun.completed_at.desc(),
            CrawlRun.id.desc(),
        )
        .limit(1)
    )


def detect_potentially_removed_pages(
    db: Session,
    competitor_id: int,
    crawl_run: CrawlRun,
) -> int:
    """
    Identify pages present in the previous complete sitemap
    but absent from the current complete sitemap.

    This only creates potentially_removed events.
    It never automatically deactivates pages.
    """

    if not crawl_run.discovery_complete:
        return 0

    previous_run = get_previous_complete_crawl(
        db,
        competitor_id,
        crawl_run.id,
    )

    if previous_run is None:
        return 0

    previous_urls = {normalize_url(url) for url in previous_run.sitemap_urls}

    current_urls = {normalize_url(url) for url in crawl_run.sitemap_urls}

    currently_discovered = {normalize_url(url) for url in crawl_run.discovered_urls}

    # Exclude pages still found through configuration
    # or homepage links, even if absent from the sitemap.

    candidates = previous_urls - current_urls - currently_discovered

    if not candidates:
        return 0

    pages = db.scalars(
        select(CrawledPage).where(
            CrawledPage.competitor_id == competitor_id,
        )
    ).all()

    page_lookup = {normalize_url(page.url): page for page in pages}

    potentially_removed = 0

    for url in candidates:

        page = page_lookup.get(url)

        if page is None:
            continue

        # Do not create repeated removal events for the same run.

        existing_change = db.scalar(
            select(ContentChange).where(
                ContentChange.page_id == page.id,
                ContentChange.crawl_run_id == crawl_run.id,
                ContentChange.change_type == "potentially_removed",
            )
        )

        if existing_change is not None:
            continue

        previous_snapshot = get_latest_snapshot(
            db,
            page.id,
        )

        change = ContentChange(
            page_id=page.id,
            crawl_run_id=crawl_run.id,
            previous_snapshot_id=(previous_snapshot.id if previous_snapshot else None),
            current_snapshot_id=None,
            change_type="potentially_removed",
            details=(
                "Page was present in the previous complete sitemap "
                "but absent from the current complete sitemap."
            ),
        )

        db.add(change)

        potentially_removed += 1

    return potentially_removed


def persist_crawl_result(
    db: Session,
    competitor_config: CompetitorConfig,
    crawl_result: CrawlResult,
) -> dict:

    try:

        # STEP 1: Register or retrieve competitor.

        competitor = get_or_create_competitor(
            db,
            competitor_config,
        )

        # STEP 2: Create crawl run.

        crawl_run = create_crawl_run(
            db,
            competitor.id,
            crawl_result,
        )

        # STEP 3: Detect changes and save snapshots.

        new_pages = 0
        modified_pages = 0
        unchanged_pages = 0

        for page_data in crawl_result.pages:

            page = save_crawled_page(
                db,
                competitor.id,
                page_data,
            )

            previous_snapshot = get_latest_snapshot(
                db,
                page.id,
            )

            current_hash = generate_content_hash(page_data)

            if previous_snapshot is None:

                change_type = "new"

                new_pages += 1

            elif previous_snapshot.content_hash != current_hash:

                change_type = "modified"

                modified_pages += 1

            else:

                change_type = "unchanged"

                unchanged_pages += 1

            # Always preserve the new observation.

            current_snapshot = save_page_snapshot(
                db,
                page.id,
                crawl_run.id,
                page_data,
            )

            # Only meaningful changes create events.

            if change_type in {"new", "modified"}:

                change = ContentChange(
                    page_id=page.id,
                    crawl_run_id=crawl_run.id,
                    previous_snapshot_id=(
                        previous_snapshot.id if previous_snapshot else None
                    ),
                    current_snapshot_id=current_snapshot.id,
                    change_type=change_type,
                    details=(
                        "First recorded observation."
                        if change_type == "new"
                        else "Page content fingerprint changed."
                    ),
                )

                db.add(change)

        # STEP 4: Detect potentially removed pages.

        potentially_removed = detect_potentially_removed_pages(
            db,
            competitor.id,
            crawl_run,
        )

        # STEP 5: Determine crawl status.

        failure_count = len(crawl_result.failures)

        if failure_count and not crawl_result.pages:

            status = "failed"

        elif failure_count or crawl_result.discovery_errors:

            status = "partial_success"

        else:

            status = "success"

        failure_details = [
            failure.model_dump(mode="json") for failure in crawl_result.failures
        ]

        # Include discovery errors without treating them
        # as failed page fetches.

        run_errors = {
            "crawl_failures": failure_details,
            "discovery_errors": crawl_result.discovery_errors,
        }

        crawl_run.completed_at = crawl_result.completed_at
        crawl_run.status = status
        crawl_run.pages_crawled = len(crawl_result.pages)
        crawl_run.failure_count = failure_count

        crawl_run.error_message = (
            json.dumps(run_errors)
            if failure_details or crawl_result.discovery_errors
            else None
        )

        # STEP 6: Store statistics.

        crawl_run.new_pages = new_pages
        crawl_run.modified_pages = modified_pages
        crawl_run.unchanged_pages = unchanged_pages

        crawl_run.potentially_removed_pages = potentially_removed

        db.commit()

        return {
            "competitor_id": competitor.id,
            "crawl_run_id": crawl_run.id,
            "status": crawl_run.status,
            "pages_saved": crawl_run.pages_crawled,
            "failures_recorded": crawl_run.failure_count,
            "snapshots_created": len(crawl_result.pages),
            "new_pages": new_pages,
            "modified_pages": modified_pages,
            "unchanged_pages": unchanged_pages,
            "potentially_removed_pages": potentially_removed,
            "discovery_complete": crawl_result.discovery_complete,
            "pages_limit_reached": crawl_result.pages_limit_reached,
        }

    except Exception:

        db.rollback()

        raise


def list_database_competitors(db: Session) -> list[dict]:

    competitors = db.scalars(select(Competitor).order_by(Competitor.name)).all()

    return [
        {
            "id": competitor.id,
            "name": competitor.name,
            "base_url": competitor.base_url,
            "created_at": competitor.created_at,
        }
        for competitor in competitors
    ]


def get_competitor_pages(
    db: Session,
    competitor_name: str,
) -> list[dict] | None:

    competitor = db.scalar(
        select(Competitor).where(
            func.lower(Competitor.name) == competitor_name.casefold()
        )
    )

    if competitor is None:
        return None

    pages = db.scalars(
        select(CrawledPage)
        .options(selectinload(CrawledPage.snapshots))
        .where(CrawledPage.competitor_id == competitor.id)
        .order_by(CrawledPage.url)
    ).all()

    return [
        {
            "id": page.id,
            "url": page.url,
            "category": page.category,
            "first_seen_at": page.first_seen_at,
            "last_seen_at": page.last_seen_at,
            "is_active": page.is_active,
            "snapshot_count": len(page.snapshots),
        }
        for page in pages
    ]


def get_crawl_run(
    db: Session,
    crawl_run_id: int,
) -> dict | None:

    crawl_run = db.get(CrawlRun, crawl_run_id)

    if crawl_run is None:
        return None

    return {
        "id": crawl_run.id,
        "competitor_id": crawl_run.competitor_id,
        "started_at": crawl_run.started_at,
        "completed_at": crawl_run.completed_at,
        "status": crawl_run.status,
        "pages_crawled": crawl_run.pages_crawled,
        "failure_count": crawl_run.failure_count,
        "discovery_complete": crawl_run.discovery_complete,
        "pages_limit_reached": crawl_run.pages_limit_reached,
        "new_pages": crawl_run.new_pages,
        "modified_pages": crawl_run.modified_pages,
        "unchanged_pages": crawl_run.unchanged_pages,
        "potentially_removed_pages": crawl_run.potentially_removed_pages,
        "error_message": crawl_run.error_message,
    }


def get_page_snapshots(
    db: Session,
    page_id: int,
) -> list[dict] | None:

    page = db.get(CrawledPage, page_id)

    if page is None:
        return None

    snapshots = db.scalars(
        select(PageSnapshot)
        .where(PageSnapshot.page_id == page_id)
        .order_by(
            PageSnapshot.captured_at.desc(),
            PageSnapshot.id.desc(),
        )
    ).all()

    return [
        {
            "id": snapshot.id,
            "crawl_run_id": snapshot.crawl_run_id,
            "title": snapshot.title,
            "description": snapshot.description,
            "headings": snapshot.headings,
            "content": snapshot.content,
            "keywords_found": snapshot.keywords_found,
            "content_hash": snapshot.content_hash,
            "status_code": snapshot.status_code,
            "captured_at": snapshot.captured_at,
        }
        for snapshot in snapshots
    ]


def get_competitor_changes(
    db: Session,
    competitor_name: str,
) -> list[dict] | None:

    competitor = db.scalar(
        select(Competitor).where(
            func.lower(Competitor.name) == competitor_name.casefold()
        )
    )

    if competitor is None:
        return None

    changes = db.scalars(
        select(ContentChange)
        .join(CrawledPage)
        .where(CrawledPage.competitor_id == competitor.id)
        .order_by(
            ContentChange.detected_at.desc(),
            ContentChange.id.desc(),
        )
    ).all()

    return [
        {
            "id": change.id,
            "page_id": change.page_id,
            "crawl_run_id": change.crawl_run_id,
            "previous_snapshot_id": change.previous_snapshot_id,
            "current_snapshot_id": change.current_snapshot_id,
            "change_type": change.change_type,
            "details": change.details,
            "detected_at": change.detected_at,
        }
        for change in changes
    ]
