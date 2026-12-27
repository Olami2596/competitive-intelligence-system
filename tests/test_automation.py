from types import SimpleNamespace

from app.automation.run_daily import run_daily_pipeline
from app.automation.run_weekly import run_weekly_pipeline


class FakeDB:
    def __init__(self):
        self.rollback_count = 0

    def rollback(self):
        self.rollback_count += 1


def test_daily_pipeline_processes_all_competitors():
    db = FakeDB()

    competitors = [
        SimpleNamespace(name="Stripe"),
        SimpleNamespace(name="PayPal"),
    ]

    class FakeCrawler:
        def crawl(self, competitor):
            return {
                "competitor": competitor.name,
            }

    def fake_persist(db, competitor, crawl_result):
        return {
            "saved": True,
            "competitor": competitor.name,
        }

    def fake_analysis(db, limit):
        return {
            "analysed": 2,
            "skipped": 0,
            "failed": 0,
        }

    result = run_daily_pipeline(
        db=db,
        competitor_loader=lambda: competitors,
        crawler_factory=FakeCrawler,
        persist_result=fake_persist,
        analysis_runner=fake_analysis,
    )

    assert result["status"] == "completed"
    assert result["competitors_configured"] == 2
    assert result["competitors_processed"] == 2
    assert result["crawl_failures"] == 0
    assert result["intelligence"]["analysed"] == 2


def test_daily_pipeline_continues_after_crawl_failure():
    db = FakeDB()

    competitors = [
        SimpleNamespace(name="Stripe"),
        SimpleNamespace(name="PayPal"),
    ]

    class FakeCrawler:
        def crawl(self, competitor):
            if competitor.name == "Stripe":
                raise RuntimeError("Simulated crawl failure")

            return {
                "competitor": competitor.name,
            }

    def fake_persist(db, competitor, crawl_result):
        return {
            "saved": True,
        }

    def fake_analysis(db, limit):
        return {
            "analysed": 1,
            "skipped": 0,
            "failed": 0,
        }

    result = run_daily_pipeline(
        db=db,
        competitor_loader=lambda: competitors,
        crawler_factory=FakeCrawler,
        persist_result=fake_persist,
        analysis_runner=fake_analysis,
    )

    assert result["status"] == "completed_with_errors"
    assert result["competitors_processed"] == 1
    assert result["crawl_failures"] == 1
    assert result["intelligence"]["analysed"] == 1
    assert db.rollback_count == 1


def test_daily_pipeline_records_analysis_failure():
    db = FakeDB()

    def fake_analysis(db, limit):
        raise RuntimeError("Simulated analysis failure")

    result = run_daily_pipeline(
        db=db,
        competitor_loader=lambda: [],
        crawler_factory=lambda: None,
        persist_result=lambda *args: {},
        analysis_runner=fake_analysis,
    )

    assert result["status"] == "completed_with_errors"
    assert result["intelligence"] is None
    assert "Simulated analysis failure" in result["intelligence_error"]
    assert db.rollback_count == 1


def test_weekly_pipeline_generates_and_publishes_report():
    db = FakeDB()

    report = SimpleNamespace(
        id=10,
        title="Competitive Intelligence Brief",
    )

    def fake_generator(db):
        return report, True

    def fake_publisher(db, report):
        return [
            {
                "destination": "notion",
                "status": "published",
            },
            {
                "destination": "slack",
                "status": "published",
            },
        ]

    result = run_weekly_pipeline(
        db=db,
        report_generator=fake_generator,
        report_publisher=fake_publisher,
    )

    assert result["status"] == "completed"
    assert result["report_id"] == 10
    assert result["report_created"] is True
    assert result["delivery_failures"] == 0


def test_weekly_pipeline_reports_delivery_failure():
    db = FakeDB()

    report = SimpleNamespace(
        id=11,
        title="Competitive Intelligence Brief",
    )

    def fake_generator(db):
        return report, False

    def fake_publisher(db, report):
        return [
            {
                "destination": "notion",
                "status": "published",
            },
            {
                "destination": "slack",
                "status": "failed",
            },
        ]

    result = run_weekly_pipeline(
        db=db,
        report_generator=fake_generator,
        report_publisher=fake_publisher,
    )

    assert result["status"] == "completed_with_errors"
    assert result["report_created"] is False
    assert result["delivery_failures"] == 1
