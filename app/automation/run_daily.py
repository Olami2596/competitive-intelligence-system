import json
import logging

from app.automation.logging_config import configure_logging
from app.crawler.config_loader import load_competitors
from app.crawler.service import CompetitorCrawler
from app.database.connection import SessionLocal
from app.database.operations import persist_crawl_result
from app.intelligence.service import run_intelligence_analysis
from app.automation.execution_history import execute_with_history

logger = logging.getLogger(__name__)


def run_daily_pipeline(
    db,
    competitor_loader=None,
    crawler_factory=None,
    persist_result=None,
    analysis_runner=None,
) -> dict:
    """
    Execute the daily competitive intelligence pipeline.

    Stages:
    1. Load configured competitors.
    2. Crawl each competitor.
    3. Persist crawl results and historical changes.
    4. Continue when an individual competitor fails.
    5. Analyse eligible changes using Gemini/Groq.
    6. Return an execution summary.
    """

    competitor_loader = competitor_loader or load_competitors
    crawler_factory = crawler_factory or CompetitorCrawler
    persist_result = persist_result or persist_crawl_result
    analysis_runner = analysis_runner or run_intelligence_analysis

    results = {
        "status": "running",
        "competitors_configured": 0,
        "competitors_processed": 0,
        "crawl_failures": 0,
        "crawl_results": [],
        "intelligence": None,
        "intelligence_error": None,
    }

    logger.info("Starting daily competitive intelligence pipeline.")

    # Stage 1: Load competitors.
    competitors = competitor_loader()

    results["competitors_configured"] = len(competitors)

    logger.info(
        "Loaded %s configured competitors.",
        len(competitors),
    )

    crawler = crawler_factory()

    # Stage 2: Crawl and persist each competitor independently.
    for competitor in competitors:
        competitor_name = competitor.name

        logger.info(
            "Starting crawl for competitor: %s",
            competitor_name,
        )

        try:
            crawl_result = crawler.crawl(competitor)

            persistence_result = persist_result(
                db,
                competitor,
                crawl_result,
            )

            results["competitors_processed"] += 1

            results["crawl_results"].append(
                {
                    "competitor_name": competitor_name,
                    "status": "completed",
                    "database": persistence_result,
                }
            )

            logger.info(
                "Successfully crawled and persisted competitor: %s",
                competitor_name,
            )

        except Exception as exc:
            db.rollback()

            results["crawl_failures"] += 1

            results["crawl_results"].append(
                {
                    "competitor_name": competitor_name,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {str(exc)[:500]}",
                }
            )

            logger.exception(
                "Crawl failed for competitor: %s",
                competitor_name,
            )

            # Continue processing the remaining competitors.
            continue

    # Stage 3: Analyse all eligible database changes.
    logger.info("Starting intelligence analysis.")

    try:
        intelligence_result = analysis_runner(
            db=db,
            limit=20,
        )

        results["intelligence"] = intelligence_result

        logger.info(
            "Intelligence analysis completed. Analysed: %s, "
            "Skipped: %s, Failed: %s.",
            intelligence_result.get("analysed", 0),
            intelligence_result.get("skipped", 0),
            intelligence_result.get("failed", 0),
        )

    except Exception as exc:
        db.rollback()

        results["intelligence_error"] = f"{type(exc).__name__}: {str(exc)[:500]}"

        logger.exception("Daily intelligence analysis failed.")

    # Stage 4: Determine overall execution status.
    intelligence_failed = results["intelligence_error"] is not None or (
        results["intelligence"] is not None
        and results["intelligence"].get("failed", 0) > 0
    )

    has_errors = results["crawl_failures"] > 0 or intelligence_failed

    results["status"] = "completed_with_errors" if has_errors else "completed"

    logger.info(
        "Daily pipeline finished with status: %s",
        results["status"],
    )

    return results


def main() -> int:
    configure_logging()
    db = SessionLocal()

    try:
        results = execute_with_history(
            "daily_pipeline",
            lambda: run_daily_pipeline(db),
        )

        print(json.dumps(results, indent=2, default=str))
        return 0 if results["status"] == "completed" else 1

    except Exception:
        db.rollback()
        logger.exception("Daily automation could not complete.")
        return 1

    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
