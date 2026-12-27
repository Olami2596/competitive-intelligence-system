from datetime import datetime, timezone

import pytest

from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.models import (
    Competitor,
    CrawlRun,
    CrawledPage,
    PageSnapshot,
)

from app.database.operations import (
    persist_crawl_result,
    list_database_competitors,
    get_competitor_pages,
    get_crawl_run,
)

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


def make_crawl_result(
    content="Stripe payments platform",
    failures=None,
):

    now = datetime.now(timezone.utc)

    page = CrawledPageData(
        competitor_name="Stripe",
        url="https://stripe.com/payments",
        category="product",
        title="Stripe Payments",
        description="Payment processing platform",
        headings=["Payments", "Online payments"],
        content=content,
        keywords_found=["payments"],
        status_code=200,
        crawled_at=now,
    )

    return CrawlResult(
        competitor_name="Stripe",
        pages_crawled=1,
        pages=[page],
        failures=failures or [],
        started_at=now,
        completed_at=now,
    )


def test_competitor_is_saved(db_session, competitor_config):

    result = make_crawl_result()

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        result,
    )

    competitors = list_database_competitors(db_session)

    assert len(competitors) == 1
    assert competitors[0]["name"] == "Stripe"
    assert persistence["status"] == "success"


def test_page_and_snapshot_are_saved(
    db_session,
    competitor_config,
):

    result = make_crawl_result()

    persist_crawl_result(
        db_session,
        competitor_config,
        result,
    )

    pages = db_session.scalars(select(CrawledPage)).all()

    snapshots = db_session.scalars(select(PageSnapshot)).all()

    assert len(pages) == 1
    assert len(snapshots) == 1

    assert snapshots[0].content == "Stripe payments platform"
    assert len(snapshots[0].content_hash) == 64


def test_repeated_crawl_creates_history_without_duplicate_pages(
    db_session,
    competitor_config,
):

    first_result = make_crawl_result(content="Original Stripe payments page")

    second_result = make_crawl_result(content="Updated Stripe payments page")

    persist_crawl_result(
        db_session,
        competitor_config,
        first_result,
    )

    persist_crawl_result(
        db_session,
        competitor_config,
        second_result,
    )

    page_count = db_session.scalar(select(func.count()).select_from(CrawledPage))

    snapshot_count = db_session.scalar(select(func.count()).select_from(PageSnapshot))

    snapshots = db_session.scalars(select(PageSnapshot).order_by(PageSnapshot.id)).all()

    assert page_count == 1
    assert snapshot_count == 2
    assert snapshots[0].content_hash != snapshots[1].content_hash


def test_failed_crawl_is_recorded(
    db_session,
    competitor_config,
):

    now = datetime.now(timezone.utc)

    failure = CrawlFailure(
        url="https://stripe.com/unavailable",
        error="ConnectionError: Website unavailable",
    )

    result = CrawlResult(
        competitor_name="Stripe",
        pages_crawled=0,
        pages=[],
        failures=[failure],
        started_at=now,
        completed_at=now,
    )

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        result,
    )

    assert persistence["status"] == "failed"
    assert persistence["pages_saved"] == 0
    assert persistence["failures_recorded"] == 1

    crawl_run = db_session.get(
        CrawlRun,
        persistence["crawl_run_id"],
    )

    assert crawl_run.status == "failed"
    assert crawl_run.error_message is not None


def test_crawl_run_can_be_retrieved(
    db_session,
    competitor_config,
):

    result = make_crawl_result()

    persistence = persist_crawl_result(
        db_session,
        competitor_config,
        result,
    )

    crawl_run = get_crawl_run(
        db_session,
        persistence["crawl_run_id"],
    )

    assert crawl_run is not None
    assert crawl_run["status"] == "success"
    assert crawl_run["pages_crawled"] == 1


def test_competitor_pages_can_be_retrieved(
    db_session,
    competitor_config,
):

    result = make_crawl_result()

    persist_crawl_result(
        db_session,
        competitor_config,
        result,
    )

    pages = get_competitor_pages(
        db_session,
        "Stripe",
    )

    assert pages is not None
    assert len(pages) == 1
    assert pages[0]["url"] == "https://stripe.com/payments"
    assert pages[0]["snapshot_count"] == 1
