from datetime import datetime, timezone

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.sqltypes import (
    Boolean,
    DateTime,
    Float,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
)

from app.database.base import Base
from app.database.connection import get_db

from app.database.models import (
    Competitor,
    CrawlRun,
    CrawledPage,
    PageSnapshot,
    ContentChange,
)

# Register the intelligence models with SQLAlchemy metadata.
from app.intelligence.models import (
    IntelligenceAnalysis,
    IntelligenceFinding,
)

from app.intelligence.repository import (
    get_analysis_candidates,
    save_analysis,
    get_analysis_by_id,
    get_competitor_analyses,
)

from app.intelligence.schemas import IntelligenceExtraction

from app.main import app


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
        autocommit=False,
        expire_on_commit=False,
    )

    session = TestingSessionLocal()

    yield session

    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _sample_value(column):
    """Generate a basic value for a required non-FK column."""
    column_type = column.type

    if isinstance(column_type, Boolean):
        return True

    if isinstance(column_type, DateTime):
        return datetime.now(timezone.utc)

    if isinstance(column_type, Integer):
        return 1

    if isinstance(column_type, Float):
        return 1.0

    if isinstance(column_type, Numeric):
        return 1

    if isinstance(column_type, JSON):
        return []

    if isinstance(column_type, (String, Text)):
        return "test value"

    if hasattr(column_type, "enums"):
        return column_type.enums[0]

    return "test value"


def _make_model(model, **overrides):
    """
    Create an ORM object while supplying values for required
    columns not covered by database defaults.
    """
    values = {}

    for column in model.__table__.columns:
        if column.name in overrides:
            continue

        if column.primary_key:
            continue

        if column.nullable:
            continue

        if column.default is not None:
            continue

        if column.server_default is not None:
            continue

        if column.foreign_keys:
            continue

        values[column.name] = _sample_value(column)

    values.update(overrides)

    return model(**values)


def create_content_change(
    db,
    competitor_name="Example Competitor",
    change_type="modified",
    url="https://example.com/pricing",
    content=(
        "Our new monthly subscription costs $29. "
        "Customers receive unlimited analytics access. "
        "Annual subscribers receive additional discounts."
    ),
):
    """Create a complete competitor/change/snapshot database graph."""

    competitor = _make_model(
        Competitor,
        name=competitor_name,
        base_url="https://example.com",
    )

    db.add(competitor)
    db.flush()

    crawl_run = _make_model(
        CrawlRun,
        competitor_id=competitor.id,
        status="success",
    )

    db.add(crawl_run)
    db.flush()

    page = _make_model(
        CrawledPage,
        competitor_id=competitor.id,
        url=url,
        category="pricing",
    )

    db.add(page)
    db.flush()

    snapshot = _make_model(
        PageSnapshot,
        page_id=page.id,
        crawl_run_id=crawl_run.id,
        title="Pricing",
        description="Our subscription plans.",
        headings=["Plans and pricing"],
        content=content,
        keywords_found=["pricing"],
        content_hash="a" * 64,
        status_code=200,
    )

    db.add(snapshot)
    db.flush()

    change = _make_model(
        ContentChange,
        page_id=page.id,
        crawl_run_id=crawl_run.id,
        previous_snapshot_id=None,
        current_snapshot_id=snapshot.id,
        change_type=change_type,
        details="Test change",
    )

    db.add(change)
    db.flush()

    return {
        "competitor": competitor,
        "crawl_run": crawl_run,
        "page": page,
        "snapshot": snapshot,
        "change": change,
    }


def create_analysis(
    db,
    change_id,
    status="completed",
):
    analysis = IntelligenceAnalysis(
        content_change_id=change_id,
        input_hash="b" * 64,
        prompt_version="1.0",
        status=status,
    )

    db.add(analysis)
    db.flush()

    return analysis


def make_extraction():
    return IntelligenceExtraction(
        summary="The competitor introduced a new pricing plan.",
        overall_significance="high",
        findings=[
            {
                "category": "pricing_change",
                "title": "New monthly subscription price",
                "factual_statement": ("The competitor introduced a $29 monthly plan."),
                "evidence": ("Our new monthly subscription costs $29."),
                "inference": (
                    "The competitor may be repositioning " "its entry-level offering."
                ),
                "business_implication": ("This could increase pricing competition."),
                "recommended_action": ("Review our entry-level pricing."),
                "confidence": 0.95,
                "priority": "high",
            }
        ],
    )


def test_new_and_failed_changes_are_analysis_candidates(db_session):
    new = create_content_change(
        db_session,
        competitor_name="New Competitor",
        change_type="new",
    )

    failed = create_content_change(
        db_session,
        competitor_name="Failed Competitor",
        change_type="modified",
    )

    completed = create_content_change(
        db_session,
        competitor_name="Completed Competitor",
        change_type="modified",
    )

    skipped = create_content_change(
        db_session,
        competitor_name="Skipped Competitor",
        change_type="modified",
    )

    removed = create_content_change(
        db_session,
        competitor_name="Removed Competitor",
        change_type="potentially_removed",
    )

    create_analysis(
        db_session,
        failed["change"].id,
        status="failed",
    )

    create_analysis(
        db_session,
        completed["change"].id,
        status="completed",
    )

    create_analysis(
        db_session,
        skipped["change"].id,
        status="skipped",
    )

    candidates = get_analysis_candidates(
        db_session,
        limit=20,
    )

    candidate_ids = {item["change"].id for item in candidates}

    assert new["change"].id in candidate_ids
    assert failed["change"].id in candidate_ids

    assert completed["change"].id not in candidate_ids
    assert skipped["change"].id not in candidate_ids
    assert removed["change"].id not in candidate_ids


def test_candidate_query_filters_by_competitor(db_session):
    first = create_content_change(
        db_session,
        competitor_name="Competitor One",
    )

    create_content_change(
        db_session,
        competitor_name="Competitor Two",
    )

    candidates = get_analysis_candidates(
        db_session,
        competitor_name="competitor one",
    )

    assert len(candidates) == 1
    assert candidates[0]["change"].id == first["change"].id


def test_save_analysis_persists_findings_and_source_url(db_session):
    graph = create_content_change(db_session)

    analysis = save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="c" * 64,
        prompt_version="1.0",
        status="completed",
        provider="gemini",
        model="test-model",
        summary="The competitor introduced a new pricing plan.",
        overall_significance="high",
        prompt_tokens=100,
        completion_tokens=80,
        extraction=make_extraction(),
    )

    assert analysis.id is not None
    assert analysis.status == "completed"
    assert analysis.provider == "gemini"
    assert analysis.model == "test-model"

    assert len(analysis.findings) == 1

    finding = analysis.findings[0]

    assert finding.category == "pricing_change"
    assert finding.source_url == graph["page"].url
    assert finding.confidence == 0.95


def test_failed_analysis_retry_updates_existing_record(db_session):
    graph = create_content_change(db_session)

    failed = save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="d" * 64,
        prompt_version="1.0",
        status="failed",
        error_message="Temporary provider failure",
    )

    original_id = failed.id

    completed = save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="e" * 64,
        prompt_version="1.0",
        status="completed",
        provider="groq",
        model="test-model",
        summary="Analysis completed after retry.",
        overall_significance="medium",
        extraction=make_extraction(),
    )

    count = db_session.scalar(
        select(func.count(IntelligenceAnalysis.id)).where(
            IntelligenceAnalysis.content_change_id == graph["change"].id
        )
    )

    assert completed.id == original_id
    assert completed.status == "completed"
    assert completed.provider == "groq"
    assert completed.error_message is None
    assert len(completed.findings) == 1
    assert count == 1


def test_analysis_can_be_retrieved_by_id(db_session):
    graph = create_content_change(db_session)

    created = save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="f" * 64,
        prompt_version="1.0",
        status="completed",
        summary="Test analysis.",
        overall_significance="low",
    )

    retrieved = get_analysis_by_id(
        db_session,
        created.id,
    )

    assert retrieved is not None
    assert retrieved.id == created.id
    assert retrieved.summary == "Test analysis."


def test_competitor_analyses_can_be_retrieved(db_session):
    graph = create_content_change(
        db_session,
        competitor_name="Example Competitor",
    )

    completed = save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="1" * 64,
        prompt_version="1.0",
        status="completed",
        summary="Completed analysis.",
        overall_significance="high",
    )

    analyses = get_competitor_analyses(
        db=db_session,
        competitor_name="Example Competitor",
    )

    assert len(analyses) == 1
    assert analyses[0].id == completed.id


def test_api_analyze_endpoint(db_session, monkeypatch):
    import app.intelligence.api as intelligence_api

    expected = {
        "competitor_name": "Example Competitor",
        "candidates_found": 1,
        "analysed": 1,
        "skipped": 0,
        "failed": 0,
        "duplicates": 0,
        "analyses": [],
    }

    monkeypatch.setattr(
        intelligence_api,
        "run_intelligence_analysis",
        lambda **kwargs: expected,
    )

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        client = TestClient(app)

        response = client.post(
            "/intelligence/analyze",
            params={
                "competitor_name": "Example Competitor",
                "limit": 10,
            },
        )

        assert response.status_code == 200
        assert response.json() == expected

    finally:
        app.dependency_overrides.pop(get_db, None)


def test_api_retrieves_competitor_intelligence(db_session):
    graph = create_content_change(
        db_session,
        competitor_name="Example Competitor",
    )

    save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="2" * 64,
        prompt_version="1.0",
        status="completed",
        summary="The competitor updated its pricing.",
        overall_significance="high",
        extraction=make_extraction(),
    )

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        client = TestClient(app)

        response = client.get("/intelligence/competitors/Example Competitor")

        assert response.status_code == 200

        data = response.json()

        assert data["competitor_name"] == "Example Competitor"
        assert data["total_analyses"] == 1
        assert len(data["analyses"][0]["findings"]) == 1

    finally:
        app.dependency_overrides.pop(get_db, None)


def test_api_retrieves_single_analysis(db_session):
    graph = create_content_change(db_session)

    analysis = save_analysis(
        db=db_session,
        content_change_id=graph["change"].id,
        input_hash="3" * 64,
        prompt_version="1.0",
        status="completed",
        summary="A test analysis.",
        overall_significance="medium",
    )

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        client = TestClient(app)

        response = client.get(f"/intelligence/analyses/{analysis.id}")

        assert response.status_code == 200
        assert response.json()["id"] == analysis.id

    finally:
        app.dependency_overrides.pop(get_db, None)


def test_api_returns_404_for_missing_analysis(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        client = TestClient(app)

        response = client.get("/intelligence/analyses/999999")

        assert response.status_code == 404

    finally:
        app.dependency_overrides.pop(get_db, None)
