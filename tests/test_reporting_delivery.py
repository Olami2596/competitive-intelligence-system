from datetime import datetime, timezone

import pytest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

# Import all model modules so SQLAlchemy registers their tables.
import app.database.models
import app.intelligence.models

from app.database.base import Base
from app.reporting.models import IntelligenceReport, ReportDelivery
from app.reporting.delivery import (
    claim_delivery,
    deliver_to_destination,
    publish_report,
    retry_report_delivery,
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        yield session

    Base.metadata.drop_all(engine)
    engine.dispose()


def make_report(db):
    report = IntelligenceReport(
        report_key="weekly:test:2026-12-21",
        report_type="weekly",
        title="Competitive Intelligence Brief",
        period_start=datetime(2026, 12, 21, tzinfo=timezone.utc),
        period_end=datetime(2026, 12, 28, tzinfo=timezone.utc),
        report_timezone="Africa/Lagos",
        status="generated",
        executive_summary="One pricing development was detected.",
        content_markdown="# Competitive Intelligence Brief",
        metrics={"analyses_completed": 1},
    )

    db.add(report)
    db.commit()
    db.refresh(report)

    return report


def get_delivery(db, report_id, destination):
    return db.scalar(
        select(ReportDelivery).where(
            ReportDelivery.report_id == report_id,
            ReportDelivery.destination == destination,
        )
    )


def test_notion_success_slack_failure_and_slack_retry(
    db_session,
    monkeypatch,
):
    report = make_report(db_session)

    calls = {
        "notion": 0,
        "slack": 0,
    }

    notion_url = "https://notion.so/test-report"

    def fake_notion(report):
        calls["notion"] += 1

        return {
            "external_id": "notion-123",
            "external_url": notion_url,
            "metadata": {},
        }

    def fake_slack(report, notion_url=None):
        calls["slack"] += 1

        assert notion_url == "https://notion.so/test-report"

        if calls["slack"] == 1:
            raise RuntimeError("Simulated Slack failure")

        return {
            "external_id": "slack-123",
            "external_url": None,
            "metadata": {},
        }

    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_notion",
        fake_notion,
    )
    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_slack",
        fake_slack,
    )

    results = publish_report(db_session, report)

    assert results[0]["status"] == "published"
    assert results[1]["status"] == "failed"

    # Retry only Slack.
    result = retry_report_delivery(
        db_session,
        report,
        "slack",
    )

    assert result["status"] == "published"

    notion_delivery = get_delivery(
        db_session,
        report.id,
        "notion",
    )
    slack_delivery = get_delivery(
        db_session,
        report.id,
        "slack",
    )

    assert notion_delivery.status == "published"
    assert notion_delivery.attempt_count == 1

    assert slack_delivery.status == "published"
    assert slack_delivery.attempt_count == 2

    assert calls["notion"] == 1
    assert calls["slack"] == 2


def test_slack_success_notion_failure_and_notion_retry(
    db_session,
    monkeypatch,
):
    report = make_report(db_session)

    calls = {
        "notion": 0,
        "slack": 0,
    }

    def fake_notion(report):
        calls["notion"] += 1

        if calls["notion"] == 1:
            raise RuntimeError("Simulated Notion failure")

        return {
            "external_id": "notion-456",
            "external_url": "https://notion.so/retried-report",
            "metadata": {},
        }

    def fake_slack(report, notion_url=None):
        calls["slack"] += 1

        assert notion_url is None

        return {
            "external_id": "slack-456",
            "external_url": None,
            "metadata": {},
        }

    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_notion",
        fake_notion,
    )
    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_slack",
        fake_slack,
    )

    results = publish_report(db_session, report)

    assert results[0]["status"] == "failed"
    assert results[1]["status"] == "published"

    # Retry only Notion.
    result = retry_report_delivery(
        db_session,
        report,
        "notion",
    )

    assert result["status"] == "published"

    notion_delivery = get_delivery(
        db_session,
        report.id,
        "notion",
    )
    slack_delivery = get_delivery(
        db_session,
        report.id,
        "slack",
    )

    assert notion_delivery.attempt_count == 2
    assert notion_delivery.status == "published"

    assert slack_delivery.attempt_count == 1
    assert slack_delivery.status == "published"

    assert calls["notion"] == 2
    assert calls["slack"] == 1


def test_publishing_twice_does_not_duplicate_deliveries(
    db_session,
    monkeypatch,
):
    report = make_report(db_session)

    calls = {
        "notion": 0,
        "slack": 0,
    }

    def fake_notion(report):
        calls["notion"] += 1

        return {
            "external_id": "notion-789",
            "external_url": "https://notion.so/report",
            "metadata": {},
        }

    def fake_slack(report, notion_url=None):
        calls["slack"] += 1

        return {
            "external_id": "slack-789",
            "external_url": None,
            "metadata": {},
        }

    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_notion",
        fake_notion,
    )
    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_slack",
        fake_slack,
    )

    publish_report(db_session, report)
    publish_report(db_session, report)

    notion_delivery = get_delivery(
        db_session,
        report.id,
        "notion",
    )
    slack_delivery = get_delivery(
        db_session,
        report.id,
        "slack",
    )

    assert calls["notion"] == 1
    assert calls["slack"] == 1

    assert notion_delivery.attempt_count == 1
    assert slack_delivery.attempt_count == 1

    assert notion_delivery.status == "published"
    assert slack_delivery.status == "published"


def test_retry_does_not_republish_already_published_destination(
    db_session,
    monkeypatch,
):
    report = make_report(db_session)

    calls = {"notion": 0}

    def fake_notion(report):
        calls["notion"] += 1

        return {
            "external_id": "notion-999",
            "external_url": "https://notion.so/report",
            "metadata": {},
        }

    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_notion",
        fake_notion,
    )

    publish_report(db_session, report)

    result = retry_report_delivery(
        db_session,
        report,
        "notion",
    )

    assert result["status"] == "published"
    assert result["attempt_count"] == 1
    assert calls["notion"] == 1


def test_ambiguous_delivery_requires_confirmation(
    db_session,
    monkeypatch,
):
    report = make_report(db_session)

    delivery = ReportDelivery(
        report_id=report.id,
        destination="notion",
        status="sending",
        attempt_count=1,
    )

    db_session.add(delivery)
    db_session.commit()
    db_session.refresh(delivery)

    calls = {"notion": 0}

    def fake_notion(report):
        calls["notion"] += 1

        return {
            "external_id": "notion-retry",
            "external_url": "https://notion.so/retry",
            "metadata": {},
        }

    monkeypatch.setattr(
        "app.reporting.delivery.publish_to_notion",
        fake_notion,
    )

    with pytest.raises(RuntimeError, match="marked as sending"):
        deliver_to_destination(
            db_session,
            report,
            "notion",
        )

    assert calls["notion"] == 0

    result = deliver_to_destination(
        db_session,
        report,
        "notion",
        confirm_ambiguous_retry=True,
    )

    assert result["status"] == "published"
    assert result["attempt_count"] == 2
    assert calls["notion"] == 1


def test_delivery_claim_can_only_be_acquired_once(
    db_session,
):
    report = make_report(db_session)

    delivery = ReportDelivery(
        report_id=report.id,
        destination="slack",
        status="pending",
        attempt_count=0,
    )

    db_session.add(delivery)
    db_session.commit()
    db_session.refresh(delivery)

    first_claim = claim_delivery(
        db_session,
        delivery.id,
        ["pending"],
    )

    second_claim = claim_delivery(
        db_session,
        delivery.id,
        ["pending"],
    )

    assert first_claim is True
    assert second_claim is False

    db_session.refresh(delivery)

    assert delivery.status == "sending"
    assert delivery.attempt_count == 1
    assert delivery.last_attempt_at is not None
