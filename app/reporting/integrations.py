import os

import httpx
from dotenv import load_dotenv

load_dotenv()

SLACK_API_URL = "https://slack.com/api/chat.postMessage"
NOTION_API_URL = "https://api.notion.com/v1/pages"


class IntegrationError(Exception):
    pass


class IntegrationConfigurationError(IntegrationError):
    pass


def get_required_env(name: str) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise IntegrationConfigurationError(
            f"Missing required environment variable: {name}"
        )

    return value


def build_slack_message(report, notion_url: str | None = None) -> str:
    metrics = report.metrics or {}
    coverage = metrics.get("crawl_coverage", {})

    lines = [
        f"*{report.title}*",
        "",
        report.executive_summary,
        "",
        "*Intelligence Overview*",
        f"• Analyses completed: {metrics.get('analyses_completed', 0)}",
        f"• Findings: {metrics.get('findings_count', 0)}",
        f"• High-priority findings: {metrics.get('high_priority_findings', 0)}",
        f"• Critical findings: {metrics.get('critical_findings', 0)}",
        "",
        "*Monitoring Coverage*",
        f"• Configured competitors: {coverage.get('configured_competitors', 0)}",
        f"• Competitors crawled: {coverage.get('competitors_crawled', 0)}",
        f"• Pages crawled: {coverage.get('pages_crawled', 0)}",
        "",
    ]

    if notion_url:
        lines.append(f"<{notion_url}|Read the full report in Notion>")
    else:
        lines.append(f"Report ID: {report.id}")

    message = "\n".join(lines)

    # Keep the complete Slack message within 3,900 characters.
    max_length = 3900
    suffix = "\n\n…Message shortened."

    if len(message) > max_length:
        message = message[: max_length - len(suffix)] + suffix

    return message


def publish_to_slack(
    report,
    notion_url: str | None = None,
) -> dict:
    token = get_required_env("SLACK_BOT_TOKEN")
    channel = get_required_env("SLACK_CHANNEL_ID")

    payload = {
        "channel": channel,
        "text": build_slack_message(report, notion_url),
        "mrkdwn": True,
        "unfurl_links": False,
    }

    try:
        response = httpx.post(
            SLACK_API_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30.0,
        )

        response.raise_for_status()
        data = response.json()

    except httpx.HTTPError as exc:
        raise IntegrationError(
            f"Slack HTTP request failed: {type(exc).__name__}"
        ) from exc

    if not data.get("ok"):
        raise IntegrationError(
            f"Slack rejected the message: {data.get('error', 'Unknown error')}"
        )

    return {
        "external_id": data.get("ts"),
        "external_url": None,
        "metadata": {
            "channel": data.get("channel"),
            "timestamp": data.get("ts"),
        },
    }


def publish_to_notion(report) -> dict:
    token = get_required_env("NOTION_API_KEY")
    parent_page_id = get_required_env("NOTION_PARENT_PAGE_ID")
    notion_version = os.getenv(
        "NOTION_VERSION",
        "2026-12-01",
    )

    payload = {
        "parent": {
            "type": "page_id",
            "page_id": parent_page_id,
        },
        "markdown": report.content_markdown,
    }

    try:
        response = httpx.post(
            NOTION_API_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": notion_version,
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=45.0,
        )

        response.raise_for_status()
        data = response.json()

    except httpx.HTTPError as exc:
        raise IntegrationError(
            f"Notion HTTP request failed: {type(exc).__name__}"
        ) from exc

    if not data.get("id"):
        raise IntegrationError("Notion did not return a page ID.")

    return {
        "external_id": data.get("id"),
        "external_url": data.get("url"),
        "metadata": {
            "object": data.get("object"),
            "parent": data.get("parent"),
        },
    }
