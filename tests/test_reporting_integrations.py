from types import SimpleNamespace

from app.reporting.integrations import (
    build_slack_message,
    publish_to_slack,
    publish_to_notion,
)


def make_report():
    return SimpleNamespace(
        id=1,
        title="Competitive Intelligence Brief",
        executive_summary="One pricing development was detected.",
        content_markdown="# Competitive Intelligence Brief\n\n## Findings\n\nTest finding.",
        metrics={
            "analyses_completed": 1,
            "findings_count": 1,
            "high_priority_findings": 0,
            "critical_findings": 0,
            "crawl_coverage": {
                "configured_competitors": 1,
                "competitors_crawled": 1,
                "pages_crawled": 20,
            },
        },
    )


def test_slack_message_contains_report_summary():
    message = build_slack_message(
        make_report(),
        "https://notion.so/example",
    )

    assert "Competitive Intelligence Brief" in message
    assert "One pricing development was detected." in message
    assert "Read the full report in Notion" in message


def test_slack_message_is_limited():
    report = make_report()
    report.executive_summary = "A" * 5000

    message = build_slack_message(report)

    assert len(message) <= 3900


def test_slack_publishing(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "test-token")
    monkeypatch.setenv("SLACK_CHANNEL_ID", "C123")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "ok": True,
                "channel": "C123",
                "ts": "1234567890.123456",
            }

    def fake_post(*args, **kwargs):
        assert kwargs["json"]["channel"] == "C123"
        assert kwargs["headers"]["Authorization"] == "Bearer test-token"
        return FakeResponse()

    monkeypatch.setattr(
        "app.reporting.integrations.httpx.post",
        fake_post,
    )

    result = publish_to_slack(make_report())

    assert result["external_id"] == "1234567890.123456"


def test_notion_publishing(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "test-token")
    monkeypatch.setenv("NOTION_PARENT_PAGE_ID", "parent-123")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "id": "notion-page-123",
                "url": "https://notion.so/notion-page-123",
                "object": "page",
                "parent": {"type": "page_id"},
            }

    def fake_post(*args, **kwargs):
        assert kwargs["json"]["parent"]["page_id"] == "parent-123"
        assert "# Competitive Intelligence Brief" in kwargs["json"]["markdown"]
        return FakeResponse()

    monkeypatch.setattr(
        "app.reporting.integrations.httpx.post",
        fake_post,
    )

    result = publish_to_notion(make_report())

    assert result["external_id"] == "notion-page-123"
    assert result["external_url"] == "https://notion.so/notion-page-123"
