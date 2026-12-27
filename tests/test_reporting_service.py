from datetime import date, datetime, timezone

from app.reporting.service import (
    calculate_reporting_period,
    build_report_key,
    calculate_metrics,
    build_executive_summary,
    build_markdown_report,
)


def test_weekly_period_starts_on_monday(monkeypatch):
    monkeypatch.setenv(
        "REPORT_TIMEZONE",
        "Africa/Lagos",
    )

    start, end, timezone_name = calculate_reporting_period(date(2026, 12, 27))

    assert timezone_name == "Africa/Lagos"

    # Sunday 27 December belongs to the week beginning Monday 21.
    assert start == datetime(
        2026,
        12,
        20,
        23,
        0,
        tzinfo=timezone.utc,
    )

    assert end == datetime(
        2026,
        12,
        27,
        23,
        0,
        tzinfo=timezone.utc,
    )


def test_report_key_is_deterministic():
    start = datetime(
        2026,
        12,
        21,
        23,
        0,
        tzinfo=timezone.utc,
    )
    end = datetime(
        2026,
        12,
        28,
        23,
        0,
        tzinfo=timezone.utc,
    )

    first = build_report_key(
        start,
        end,
        "Africa/Lagos",
    )

    second = build_report_key(
        start,
        end,
        "Africa/Lagos",
    )

    assert first == second


def test_empty_reporting_period_has_clear_summary():
    coverage = {
        "configured_competitors": 3,
        "competitors_crawled": 0,
        "competitor_names_crawled": [],
        "crawl_runs": 0,
        "crawl_runs_with_failures": 0,
        "pages_crawled": 0,
    }

    metrics = calculate_metrics([], coverage)

    summary = build_executive_summary(
        [],
        metrics,
    )

    assert metrics["analyses_completed"] == 0
    assert metrics["findings_count"] == 0
    assert "No completed intelligence analyses" in summary


def test_empty_report_contains_all_sections():
    start = datetime(
        2026,
        12,
        21,
        23,
        0,
        tzinfo=timezone.utc,
    )
    end = datetime(
        2026,
        12,
        28,
        23,
        0,
        tzinfo=timezone.utc,
    )

    coverage = {
        "configured_competitors": 3,
        "competitors_crawled": 0,
        "competitor_names_crawled": [],
        "crawl_runs": 0,
        "crawl_runs_with_failures": 0,
        "pages_crawled": 0,
    }

    metrics = calculate_metrics([], coverage)

    summary = build_executive_summary([], metrics)

    markdown = build_markdown_report(
        start,
        end,
        "Africa/Lagos",
        [],
        metrics,
        summary,
    )

    expected_sections = [
        "Executive Summary",
        "Intelligence Overview",
        "Key Competitive Developments",
        "Competitor-by-Competitor Analysis",
        "Strategic Recommendations",
        "Monitoring Coverage and Limitations",
    ]

    for section in expected_sections:
        assert section in markdown


def test_executive_summary_uses_correct_singular_wording():
    metrics = {
        "analyses_completed": 1,
        "findings_count": 1,
        "high_priority_findings": 0,
        "critical_findings": 0,
    }

    analysis_rows = [
        (
            type("Analysis", (), {})(),
            None,
            None,
            type("Competitor", (), {"name": "Stripe"})(),
        )
    ]

    summary = build_executive_summary(
        analysis_rows,
        metrics,
    )

    assert "1 intelligence analysis," in summary
    assert "1 finding across 1 competitor." in summary
    assert "analysis(es)" not in summary
    assert "finding(s)" not in summary


from app.reporting.schemas import ReportResponse


def test_report_response_adds_utc_to_naive_timestamps():
    response = ReportResponse(
        id=1,
        report_key="test-report",
        report_type="weekly",
        title="Test Report",
        period_start=datetime(2026, 12, 20, 23, 0),
        period_end=datetime(2026, 12, 27, 23, 0),
        report_timezone="Africa/Lagos",
        status="generated",
        executive_summary="Test summary",
        content_markdown="# Test",
        metrics={},
        generated_at=datetime(2026, 12, 27, 10, 0),
    )

    assert response.period_start.tzinfo == timezone.utc
    assert response.period_end.tzinfo == timezone.utc
    assert response.generated_at.tzinfo == timezone.utc
