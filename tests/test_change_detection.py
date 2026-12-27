from datetime import datetime, timezone

import pytest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base

from app.database.models import (
    Competitor,
    CrawlRun,
    CrawledPage,
    PageSnapshot,
    ContentChange,
)

from app.database.operations import persist_crawl_result

from app.crawler.models import (
    CompetitorConfig,
    CrawledPage as CrawledPageData,
    CrawlFailure,
    CrawlResult,
)


@pytest.fixture
def db_session():

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    db = TestingSessionLocal()

    try:
        yield db

    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def competitor_config():

    return CompetitorConfig(
        name="Stripe",
        base_url="https://stripe.com/",
        keywords=["payments", "pricing"],
    )


def make_page(url, content, title="Stripe page"):

    return CrawledPageData(
        competitor_name="Stripe",
        url=url,
        category="product",
        title=title,
        description="Stripe competitor page",
        headings=["Payments"],
        content=content,
        keywords_found=["payments"],
        status_code=200,
        crawled_at=datetime.now(timezone.utc),
    )


def make_result(
    pages,
    sitemap_urls=None,
    discovered_urls=None,
    discovery_complete=False,
    failures=None,
):

    now = datetime.now(timezone.utc)

    return CrawlResult(
        competitor_name="Stripe",
        pages_crawled=len(pages),
        pages=pages,
        failures=failures or [],
        started_at=now,
        completed_at=now,
        sitemap_urls=sitemap_urls or [],
        discovered_urls=discovered_urls or [],
        discovery_complete=discovery_complete,
    )


def get_changes(db):

    return db.scalars(select(ContentChange).order_by(ContentChange.id)).all()


def test_new_page_is_detected(
    db_session,
    competitor_config,
):

    page = make_page(
        "https://stripe.com/payments",
        "Original payment content",
    )

    result = make_result([page])

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        result,
    )

    assert persistence["new_pages"] == 1
    assert persistence["modified_pages"] == 0
    assert persistence["unchanged_pages"] == 0

    changes = get_changes(db_session)

    assert len(changes) == 1
    assert changes[0].change_type == "new"


def test_unchanged_page_creates_snapshot_without_change_event(
    db_session,
    competitor_config,
):

    page_one = make_page(
        "https://stripe.com/payments",
        "Original payment content",
    )

    page_two = make_page(
        "https://stripe.com/payments",
        "Original payment content",
    )

    first_result = make_result([page_one])

    second_result = make_result([page_two])

    persist_crawl_result(
        db_session,
        competitor_config,
        first_result,
    )

    second_persistence = persist_crawl_result(
        db_session,
        competitor_config,
        second_result,
    )

    assert second_persistence["unchanged_pages"] == 1
    assert second_persistence["modified_pages"] == 0

    snapshots = db_session.scalars(select(PageSnapshot)).all()

    assert len(snapshots) == 2

    changes = get_changes(db_session)

    # Only the original "new" event exists.

    assert len(changes) == 1
    assert changes[0].change_type == "new"


def test_modified_page_is_detected(
    db_session,
    competitor_config,
):

    original_page = make_page(
        "https://stripe.com/pricing",
        "Original pricing information",
    )

    updated_page = make_page(
        "https://stripe.com/pricing",
        "Updated pricing information",
    )

    persist_crawl_result(
        db_session,
        competitor_config,
        make_result([original_page]),
    )

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        make_result([updated_page]),
    )

    assert persistence["modified_pages"] == 1

    changes = get_changes(db_session)

    assert len(changes) == 2
    assert changes[0].change_type == "new"
    assert changes[1].change_type == "modified"

    assert changes[1].previous_snapshot_id is not None
    assert changes[1].current_snapshot_id is not None


def test_potentially_removed_page_is_detected(
    db_session,
    competitor_config,
):

    pricing_url = "https://stripe.com/pricing"
    payments_url = "https://stripe.com/payments"

    first_result = make_result(
        pages=[
            make_page(pricing_url, "Pricing information"),
            make_page(payments_url, "Payment information"),
        ],
        sitemap_urls=[pricing_url, payments_url],
        discovered_urls=[pricing_url, payments_url],
        discovery_complete=True,
    )

    persist_crawl_result(
        db_session,
        competitor_config,
        first_result,
    )

    second_result = make_result(
        pages=[
            make_page(pricing_url, "Pricing information"),
        ],
        sitemap_urls=[pricing_url],
        discovered_urls=[pricing_url],
        discovery_complete=True,
    )

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        second_result,
    )

    assert persistence["potentially_removed_pages"] == 1

    removed_change = db_session.scalar(
        select(ContentChange).where(ContentChange.change_type == "potentially_removed")
    )

    assert removed_change is not None
    assert removed_change.current_snapshot_id is None
    assert removed_change.previous_snapshot_id is not None

    removed_page = db_session.scalar(
        select(CrawledPage).where(CrawledPage.url == payments_url)
    )

    # A potential removal never automatically deletes or deactivates
    # the historical page.

    assert removed_page is not None
    assert removed_page.is_active is True


def test_incomplete_sitemap_does_not_mark_page_removed(
    db_session,
    competitor_config,
):

    pricing_url = "https://stripe.com/pricing"
    payments_url = "https://stripe.com/payments"

    first_result = make_result(
        pages=[
            make_page(pricing_url, "Pricing information"),
            make_page(payments_url, "Payment information"),
        ],
        sitemap_urls=[pricing_url, payments_url],
        discovered_urls=[pricing_url, payments_url],
        discovery_complete=True,
    )

    persist_crawl_result(
        db_session,
        competitor_config,
        first_result,
    )

    second_result = make_result(
        pages=[
            make_page(pricing_url, "Pricing information"),
        ],
        sitemap_urls=[pricing_url],
        discovered_urls=[pricing_url],
        discovery_complete=False,
    )

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        second_result,
    )

    assert persistence["potentially_removed_pages"] == 0

    changes = get_changes(db_session)

    assert not any(change.change_type == "potentially_removed" for change in changes)


def test_failed_page_fetch_does_not_mark_page_removed(
    db_session,
    competitor_config,
):

    pricing_url = "https://stripe.com/pricing"
    payments_url = "https://stripe.com/payments"

    first_result = make_result(
        pages=[
            make_page(pricing_url, "Pricing information"),
            make_page(payments_url, "Payment information"),
        ],
        sitemap_urls=[pricing_url, payments_url],
        discovered_urls=[pricing_url, payments_url],
        discovery_complete=True,
    )

    persist_crawl_result(
        db_session,
        competitor_config,
        first_result,
    )

    failure = CrawlFailure(
        url=payments_url,
        error="ConnectionError: Unable to retrieve page",
    )

    second_result = make_result(
        pages=[
            make_page(pricing_url, "Pricing information"),
        ],
        sitemap_urls=[pricing_url, payments_url],
        discovered_urls=[pricing_url, payments_url],
        discovery_complete=True,
        failures=[failure],
    )

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        second_result,
    )

    assert persistence["potentially_removed_pages"] == 0

    changes = get_changes(db_session)

    assert not any(change.change_type == "potentially_removed" for change in changes)
