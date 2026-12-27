import json
import logging
import time
import uuid

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Any

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[2]
HISTORY_DIR = BASE_DIR / "logs"
HISTORY_FILE = HISTORY_DIR / "execution_history.jsonl"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _summarise_result(result: Any) -> dict:
    """Keep execution history concise and JSON serialisable."""
    if not isinstance(result, dict):
        return {"result": str(result)[:500]}

    useful_fields = (
        "status",
        "competitors_configured",
        "competitors_processed",
        "crawl_failures",
        "intelligence_error",
        "report_id",
        "report_created",
        "delivery_failures",
    )

    summary = {key: result[key] for key in useful_fields if key in result}

    intelligence = result.get("intelligence")
    if isinstance(intelligence, dict):
        summary["intelligence"] = {
            key: intelligence[key]
            for key in ("analysed", "skipped", "failed", "duplicates")
            if key in intelligence
        }

    return summary


def record_execution(record: dict) -> None:
    """Append one execution record without replacing previous history."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    with HISTORY_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, default=str) + "\n")


def execute_with_history(
    job_name: str,
    operation: Callable[[], Any],
) -> Any:
    run_id = str(uuid.uuid4())
    started_at = _utc_now()
    start_clock = time.perf_counter()
    status = "failed"

    logger.info(
        "Execution started. Job: %s | Run ID: %s",
        job_name,
        run_id,
    )

    try:
        result = operation()

        status = (
            result.get("status", "completed")
            if isinstance(result, dict)
            else "completed"
        )

        record = {
            "run_id": run_id,
            "job_name": job_name,
            "started_at": started_at.isoformat(),
            "finished_at": _utc_now().isoformat(),
            "duration_seconds": round(time.perf_counter() - start_clock, 3),
            "status": status,
            "summary": _summarise_result(result),
            "error": None,
        }

        record_execution(record)
        return result

    except Exception as exc:
        record = {
            "run_id": run_id,
            "job_name": job_name,
            "started_at": started_at.isoformat(),
            "finished_at": _utc_now().isoformat(),
            "duration_seconds": round(time.perf_counter() - start_clock, 3),
            "status": "failed",
            "summary": {},
            "error": f"{type(exc).__name__}: {str(exc)[:1000]}",
        }

        try:
            record_execution(record)
        except Exception:
            logger.exception("Could not save failed execution history.")

        logger.exception(
            "Execution failed. Job: %s | Run ID: %s",
            job_name,
            run_id,
        )
        raise

    finally:
        logger.info(
            "Execution finished. Job: %s | Run ID: %s | Status: %s",
            job_name,
            run_id,
            status,
        )
