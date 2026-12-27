import json
import logging

from app.automation.logging_config import configure_logging
from app.database.connection import SessionLocal
from app.reporting.delivery import publish_report
from app.reporting.service import generate_weekly_report
from app.automation.execution_history import execute_with_history

logger = logging.getLogger(__name__)


def run_weekly_pipeline(
    db,
    report_generator=None,
    report_publisher=None,
) -> dict:
    """
    Execute weekly report generation and distribution.

    Stages:
    1. Generate or retrieve the weekly report.
    2. Publish the report to Notion and Slack.
    3. Record individual delivery outcomes.
    4. Return an execution summary.
    """

    report_generator = report_generator or generate_weekly_report
    report_publisher = report_publisher or publish_report

    logger.info("Starting weekly reporting pipeline.")

    # Stage 1: Generate or retrieve the existing weekly report.
    report, created = report_generator(db)

    logger.info(
        "Weekly report %s. Report ID: %s",
        "generated" if created else "already exists",
        report.id,
    )

    # Stage 2: Publish to the configured destinations.
    deliveries = report_publisher(
        db,
        report,
    )

    delivery_failures = [
        delivery for delivery in deliveries if delivery["status"] != "published"
    ]

    results = {
        "status": ("completed" if not delivery_failures else "completed_with_errors"),
        "report_id": report.id,
        "report_created": created,
        "report_title": report.title,
        "deliveries": deliveries,
        "delivery_failures": len(delivery_failures),
    }

    logger.info(
        "Weekly pipeline finished. Report ID: %s. " "Delivery failures: %s.",
        report.id,
        len(delivery_failures),
    )

    return results


def main() -> int:
    configure_logging()
    db = SessionLocal()

    try:
        results = execute_with_history(
            "weekly_pipeline",
            lambda: run_weekly_pipeline(db),
        )

        print(json.dumps(results, indent=2, default=str))
        return 0 if results["status"] == "completed" else 1

    except Exception:
        db.rollback()
        logger.exception("Weekly reporting automation could not complete.")
        return 1

    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
