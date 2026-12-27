from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from app.reporting.config import get_report_timezone
from app.reporting.models import IntelligenceReport
from app.reporting.repository import (
    get_completed_analyses,
    get_crawl_coverage,
    get_report_by_key,
    save_report,
)

PRIORITY_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}

SIGNIFICANCE_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
}


def calculate_reporting_period(
    week_of: date | None = None,
) -> tuple[datetime, datetime, str]:
    """
    Return Monday 00:00 and the following Monday 00:00
    in the configured reporting timezone.
    """

    report_timezone = get_report_timezone()

    local_today = datetime.now(report_timezone).date()

    reference_date = week_of or local_today

    monday = reference_date - timedelta(days=reference_date.weekday())

    following_monday = monday + timedelta(days=7)

    local_start = datetime.combine(
        monday,
        time.min,
        tzinfo=report_timezone,
    )

    local_end = datetime.combine(
        following_monday,
        time.min,
        tzinfo=report_timezone,
    )

    # Database timestamps are stored as UTC instants.
    utc_start = local_start.astimezone(timezone.utc)
    utc_end = local_end.astimezone(timezone.utc)

    return utc_start, utc_end, report_timezone.key


def build_report_key(
    period_start: datetime,
    period_end: datetime,
    timezone_name: str,
) -> str:
    return (
        f"weekly:{timezone_name}:"
        f"{period_start.isoformat()}:"
        f"{period_end.isoformat()}"
    )


def format_period(
    period_start: datetime,
    period_end: datetime,
    timezone_name: str,
) -> tuple[str, str]:
    from zoneinfo import ZoneInfo

    report_timezone = ZoneInfo(timezone_name)

    local_start = period_start.astimezone(report_timezone)
    local_end = period_end.astimezone(report_timezone)

    # The end is exclusive, so display the preceding Sunday.
    display_end = (local_end - timedelta(days=1)).date()

    return (
        local_start.strftime("%d %B %Y"),
        display_end.strftime("%d %B %Y"),
    )


def calculate_metrics(
    analysis_rows: list,
    crawl_coverage: dict,
) -> dict:
    analyses = [analysis for analysis, _, _, _ in analysis_rows]

    findings = [finding for analysis in analyses for finding in analysis.findings]

    priorities = {
        priority: sum(
            1 for finding in findings if str(finding.priority).lower() == priority
        )
        for priority in PRIORITY_ORDER
    }

    significances = {
        significance: sum(
            1
            for analysis in analyses
            if str(analysis.overall_significance).lower() == significance
        )
        for significance in SIGNIFICANCE_ORDER
    }

    return {
        "analyses_completed": len(analyses),
        "findings_count": len(findings),
        "high_priority_findings": (priorities["high"] + priorities["critical"]),
        "critical_findings": priorities["critical"],
        "priority_breakdown": priorities,
        "significance_breakdown": significances,
        "competitors_with_analyses": len(
            {competitor.name for _, _, _, competitor in analysis_rows}
        ),
        "crawl_coverage": crawl_coverage,
    }


def _sort_findings(findings: list) -> list:
    return sorted(
        findings,
        key=lambda finding: (
            PRIORITY_ORDER.get(
                str(finding.priority).lower(),
                99,
            ),
            -finding.confidence,
        ),
    )


def build_executive_summary(
    analysis_rows: list,
    metrics: dict,
) -> str:
    analyses_count = metrics["analyses_completed"]
    findings_count = metrics["findings_count"]

    if not analyses_count:
        return (
            "No completed intelligence analyses were recorded "
            "during this reporting period. No qualifying "
            "competitive developments can therefore be "
            "reported from the available intelligence data."
        )

    critical = metrics["critical_findings"]
    high = metrics["high_priority_findings"] - critical

    competitors = sorted({competitor.name for _, _, _, competitor in analysis_rows})

    analysis_word = "analysis" if analyses_count == 1 else "analyses"
    finding_word = "finding" if findings_count == 1 else "findings"
    competitor_word = "competitor" if len(competitors) == 1 else "competitors"

    summary = (
        f"The system completed {analyses_count} intelligence "
        f"{analysis_word}, identifying {findings_count} "
        f"{finding_word} across {len(competitors)} "
        f"{competitor_word}."
    )

    if critical or high:
        summary += (
            f" There were {critical} critical and "
            f"{high} additional high-priority findings "
            "requiring attention."
        )
    else:
        summary += " No critical or high-priority findings " "were recorded."

    return summary


def build_markdown_report(
    period_start: datetime,
    period_end: datetime,
    timezone_name: str,
    analysis_rows: list,
    metrics: dict,
    executive_summary: str,
) -> str:
    display_start, display_end = format_period(
        period_start,
        period_end,
        timezone_name,
    )

    lines = [
        "# Competitive Intelligence Brief",
        "",
        f"**Reporting period:** {display_start} – {display_end}",
        f"**Timezone:** {timezone_name}",
        "",
        "## 1. Executive Summary",
        "",
        executive_summary,
        "",
        "## 2. Intelligence Overview",
        "",
        f"- Configured competitors: "
        f"{metrics['crawl_coverage']['configured_competitors']}",
        f"- Competitors crawled: "
        f"{metrics['crawl_coverage']['competitors_crawled']} of "
        f"{metrics['crawl_coverage']['configured_competitors']}",
        f"- Competitors with completed analyses: "
        f"{metrics['competitors_with_analyses']}",
        f"- Completed analyses: {metrics['analyses_completed']}",
        f"- Total findings: {metrics['findings_count']}",
        f"- High-priority findings: " f"{metrics['high_priority_findings']}",
        f"- Critical findings: {metrics['critical_findings']}",
        "",
        "### Finding Priority Breakdown",
        "",
    ]

    for priority, count in metrics["priority_breakdown"].items():
        lines.append(f"- {priority.title()}: {count}")

    lines.extend(
        [
            "",
            "## 3. Key Competitive Developments",
            "",
        ]
    )

    if not analysis_rows:
        lines.extend(
            [
                "No completed intelligence analyses were available "
                "for this reporting period.",
                "",
            ]
        )

    else:
        for analysis, change, page, competitor in analysis_rows:
            findings = _sort_findings(analysis.findings)

            if not findings:
                continue

            for finding in findings:
                lines.extend(
                    [
                        f"### {finding.title}",
                        "",
                        f"**Competitor:** {competitor.name}",
                        f"**Category:** {finding.category}",
                        f"**Priority:** {finding.priority.title()}",
                        f"**Significance:** "
                        f"{(analysis.overall_significance or 'Not specified').title()}",
                        f"**Confidence:** {finding.confidence:.0%}",
                        "",
                        "**Observed development**",
                        "",
                        finding.factual_statement,
                        "",
                        "**Evidence**",
                        "",
                        f"> {finding.evidence}",
                        "",
                        f"**Source:** [{page.url}]({finding.source_url})",
                        "",
                        "**Interpretation**",
                        "",
                        finding.inference or "No additional inference recorded.",
                        "",
                        "**Business implication**",
                        "",
                        finding.business_implication
                        or "No business implication recorded.",
                        "",
                        "**Recommended action**",
                        "",
                        finding.recommended_action or "No recommended action recorded.",
                        "",
                        f"*Analysis ID: {analysis.id} | "
                        f"Content change ID: {change.id}*",
                        "",
                        "---",
                        "",
                    ]
                )

    lines.extend(
        [
            "## 4. Competitor-by-Competitor Analysis",
            "",
        ]
    )

    if not analysis_rows:
        lines.append("No competitor analyses were completed.")
        lines.append("")

    else:
        competitor_groups = {}

        for analysis, change, page, competitor in analysis_rows:
            competitor_groups.setdefault(
                competitor.name,
                [],
            ).append((analysis, change, page))

        for competitor_name in sorted(competitor_groups):
            entries = competitor_groups[competitor_name]

            lines.append(f"### {competitor_name}")
            lines.append("")

            for analysis, change, page in entries:
                lines.append(
                    f"- **{analysis.overall_significance or 'Not specified'} "
                    f"significance:** {analysis.summary or 'No summary recorded.'}"
                )
                lines.append(f"  - Source: {page.url}")
                lines.append(f"  - Change type: {change.change_type}")

            lines.append("")

    lines.extend(
        [
            "## 5. Strategic Recommendations",
            "",
        ]
    )

    recommendations = []

    for analysis, _, _, competitor in analysis_rows:
        for finding in _sort_findings(analysis.findings):
            if finding.recommended_action.strip():
                recommendations.append(
                    (
                        PRIORITY_ORDER.get(
                            str(finding.priority).lower(),
                            99,
                        ),
                        finding.confidence,
                        competitor.name,
                        finding.title,
                        finding.recommended_action,
                    )
                )

    recommendations.sort(key=lambda item: (item[0], -item[1]))

    if recommendations:
        for _, _, competitor, title, action in recommendations:
            lines.append(f"- **{competitor} — {title}:** {action}")
    else:
        lines.append(
            "No strategic recommendations were recorded " "in the completed analyses."
        )

    lines.extend(
        [
            "",
            "## 6. Monitoring Coverage and Limitations",
            "",
            f"- Crawl runs: {metrics['crawl_coverage']['crawl_runs']}",
            f"- Crawl runs with failures: "
            f"{metrics['crawl_coverage']['crawl_runs_with_failures']}",
            f"- Pages crawled: {metrics['crawl_coverage']['pages_crawled']}",
            f"- Competitors crawled: "
            f"{metrics['crawl_coverage']['competitors_crawled']} of "
            f"{metrics['crawl_coverage']['configured_competitors']}",
            "",
            "This report is based on completed intelligence analyses "
            "and recorded crawl activity within the reporting period. "
            "It does not treat unanalysed changes or incomplete crawl "
            "discovery as confirmed competitive developments. "
            "Findings, evidence, confidence, and recommendations "
            "are reproduced from the stored intelligence records.",
            "",
        ]
    )

    return "\n".join(lines)


def generate_weekly_report(
    db: Session,
    week_of: date | None = None,
) -> tuple[IntelligenceReport, bool]:
    period_start, period_end, timezone_name = calculate_reporting_period(week_of)

    report_key = build_report_key(
        period_start,
        period_end,
        timezone_name,
    )

    existing_report = get_report_by_key(
        db,
        report_key,
    )

    if existing_report:
        return existing_report, False

    analysis_rows = get_completed_analyses(
        db,
        period_start,
        period_end,
    )

    crawl_coverage = get_crawl_coverage(
        db,
        period_start,
        period_end,
    )

    metrics = calculate_metrics(
        analysis_rows,
        crawl_coverage,
    )

    executive_summary = build_executive_summary(
        analysis_rows,
        metrics,
    )

    content_markdown = build_markdown_report(
        period_start,
        period_end,
        timezone_name,
        analysis_rows,
        metrics,
        executive_summary,
    )

    display_start, display_end = format_period(
        period_start,
        period_end,
        timezone_name,
    )

    report = IntelligenceReport(
        report_key=report_key,
        report_type="weekly",
        title=(
            f"Competitive Intelligence Brief — " f"{display_start} to {display_end}"
        ),
        period_start=period_start,
        period_end=period_end,
        report_timezone=timezone_name,
        status="generated",
        executive_summary=executive_summary,
        content_markdown=content_markdown,
        metrics=metrics,
    )

    analysis_ids = [analysis.id for analysis, _, _, _ in analysis_rows]

    report = save_report(
        db,
        report,
        analysis_ids,
    )

    return report, True
