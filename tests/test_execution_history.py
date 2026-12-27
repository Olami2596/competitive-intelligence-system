import json

import pytest

from app.automation import execution_history


def test_successful_execution_is_recorded(tmp_path, monkeypatch):
    history_file = tmp_path / "execution_history.jsonl"

    monkeypatch.setattr(
        execution_history,
        "HISTORY_FILE",
        history_file,
    )
    monkeypatch.setattr(
        execution_history,
        "HISTORY_DIR",
        tmp_path,
    )

    result = execution_history.execute_with_history(
        "daily_pipeline",
        lambda: {
            "status": "completed",
            "competitors_configured": 3,
            "competitors_processed": 3,
            "crawl_failures": 0,
        },
    )

    assert result["status"] == "completed"
    assert history_file.exists()

    record = json.loads(history_file.read_text(encoding="utf-8"))

    assert record["job_name"] == "daily_pipeline"
    assert record["status"] == "completed"
    assert record["summary"]["competitors_processed"] == 3
    assert record["error"] is None
    assert record["run_id"]
    assert record["duration_seconds"] >= 0
    assert record["started_at"]
    assert record["finished_at"]


def test_failed_execution_is_recorded_and_reraises(tmp_path, monkeypatch):
    history_file = tmp_path / "execution_history.jsonl"

    monkeypatch.setattr(
        execution_history,
        "HISTORY_FILE",
        history_file,
    )
    monkeypatch.setattr(
        execution_history,
        "HISTORY_DIR",
        tmp_path,
    )

    def failing_operation():
        raise RuntimeError("Simulated failure")

    with pytest.raises(RuntimeError, match="Simulated failure"):
        execution_history.execute_with_history(
            "weekly_pipeline",
            failing_operation,
        )

    record = json.loads(history_file.read_text(encoding="utf-8"))

    assert record["job_name"] == "weekly_pipeline"
    assert record["status"] == "failed"
    assert "Simulated failure" in record["error"]


def test_completed_with_errors_status_is_preserved(tmp_path, monkeypatch):
    history_file = tmp_path / "execution_history.jsonl"

    monkeypatch.setattr(
        execution_history,
        "HISTORY_FILE",
        history_file,
    )
    monkeypatch.setattr(
        execution_history,
        "HISTORY_DIR",
        tmp_path,
    )

    result = execution_history.execute_with_history(
        "daily_pipeline",
        lambda: {
            "status": "completed_with_errors",
            "competitors_configured": 3,
            "competitors_processed": 2,
            "crawl_failures": 1,
        },
    )

    assert result["status"] == "completed_with_errors"

    record = json.loads(history_file.read_text(encoding="utf-8"))

    assert record["status"] == "completed_with_errors"
    assert record["summary"]["crawl_failures"] == 1


def test_multiple_executions_append_to_history(tmp_path, monkeypatch):
    history_file = tmp_path / "execution_history.jsonl"

    monkeypatch.setattr(
        execution_history,
        "HISTORY_FILE",
        history_file,
    )
    monkeypatch.setattr(
        execution_history,
        "HISTORY_DIR",
        tmp_path,
    )

    for _ in range(3):
        execution_history.execute_with_history(
            "daily_pipeline",
            lambda: {"status": "completed"},
        )

    records = [
        json.loads(line)
        for line in history_file.read_text(encoding="utf-8").splitlines()
    ]

    assert len(records) == 3
    assert len({record["run_id"] for record in records}) == 3
