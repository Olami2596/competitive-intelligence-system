from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.reporting.models import ReportDelivery
from app.reporting.integrations import (
    publish_to_slack,
    publish_to_notion,
)

DESTINATIONS = {"slack", "notion"}


def utc_now():
    return datetime.now(timezone.utc)


def get_or_create_delivery(db, report_id: int, destination: str):
    delivery = db.scalar(
        select(ReportDelivery).where(
            ReportDelivery.report_id == report_id,
            ReportDelivery.destination == destination,
        )
    )

    if delivery:
        return delivery

    delivery = ReportDelivery(
        report_id=report_id,
        destination=destination,
        status="pending",
        attempt_count=0,
    )

    db.add(delivery)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

    return db.scalar(
        select(ReportDelivery).where(
            ReportDelivery.report_id == report_id,
            ReportDelivery.destination == destination,
        )
    )


def claim_delivery(db, delivery_id: int, allowed_statuses: list[str]) -> bool:
    statement = (
        update(ReportDelivery)
        .where(
            ReportDelivery.id == delivery_id,
            ReportDelivery.status.in_(allowed_statuses),
        )
        .values(
            status="sending",
            attempt_count=ReportDelivery.attempt_count + 1,
            last_attempt_at=utc_now(),
            error_message=None,
        )
    )

    result = db.execute(statement)
    db.commit()

    return result.rowcount == 1


def update_delivery(
    db,
    delivery_id: int,
    status: str,
    external_id: str | None = None,
    external_url: str | None = None,
    error_message: str | None = None,
    response_metadata: dict | None = None,
):
    delivery = db.get(ReportDelivery, delivery_id)

    delivery.status = status
    delivery.external_id = external_id
    delivery.external_url = external_url
    delivery.error_message = error_message
    delivery.response_metadata = response_metadata or {}

    if status == "published":
        delivery.published_at = utc_now()

    db.commit()
    db.refresh(delivery)

    return delivery


def delivery_to_dict(delivery: ReportDelivery) -> dict:
    return {
        "id": delivery.id,
        "destination": delivery.destination,
        "status": delivery.status,
        "attempt_count": delivery.attempt_count,
        "external_id": delivery.external_id,
        "external_url": delivery.external_url,
        "error_message": delivery.error_message,
        "last_attempt_at": delivery.last_attempt_at,
        "published_at": delivery.published_at,
    }


def deliver_to_destination(
    db,
    report,
    destination: str,
    notion_url: str | None = None,
    retry: bool = False,
    confirm_ambiguous_retry: bool = False,
) -> dict:
    if destination not in DESTINATIONS:
        raise ValueError("Destination must be slack or notion.")

    delivery = get_or_create_delivery(
        db,
        report.id,
        destination,
    )

    if delivery.status == "published":
        return delivery_to_dict(delivery)

    if delivery.status == "sending":
        if not confirm_ambiguous_retry:
            raise RuntimeError(
                "This delivery is marked as sending. Verify the destination "
                "before using confirm_ambiguous_retry=true."
            )

        # An earlier process may have reached the provider but failed
        # before saving its response. A forced retry can create a duplicate.
        delivery.status = "failed"
        delivery.error_message = (
            "Previous attempt had an ambiguous outcome; manual retry requested."
        )
        db.commit()

        retry = True

    if delivery.status == "failed" and not retry:
        return delivery_to_dict(delivery)

    allowed_statuses = ["pending"]

    if retry:
        allowed_statuses.append("failed")

    if not claim_delivery(
        db,
        delivery.id,
        allowed_statuses,
    ):
        db.refresh(delivery)
        return delivery_to_dict(delivery)

    try:
        if destination == "notion":
            result = publish_to_notion(report)

        else:
            result = publish_to_slack(
                report,
                notion_url=notion_url,
            )

        delivery = update_delivery(
            db=db,
            delivery_id=delivery.id,
            status="published",
            external_id=result["external_id"],
            external_url=result["external_url"],
            response_metadata=result["metadata"],
        )

    except Exception as exc:
        delivery = update_delivery(
            db=db,
            delivery_id=delivery.id,
            status="failed",
            error_message=str(exc)[:2000],
        )

    return delivery_to_dict(delivery)


def publish_report(db, report) -> list[dict]:
    # Notion first, so Slack can include the full report URL.
    notion_result = deliver_to_destination(
        db,
        report,
        "notion",
    )

    notion_url = (
        notion_result.get("external_url")
        if notion_result["status"] == "published"
        else None
    )

    slack_result = deliver_to_destination(
        db,
        report,
        "slack",
        notion_url=notion_url,
    )

    return [notion_result, slack_result]


def retry_report_delivery(
    db,
    report,
    destination: str,
    confirm_ambiguous_retry: bool = False,
) -> dict:
    if destination not in DESTINATIONS:
        raise ValueError("Destination must be slack or notion.")

    notion_url = None

    if destination == "slack":
        notion_delivery = db.scalar(
            select(ReportDelivery).where(
                ReportDelivery.report_id == report.id,
                ReportDelivery.destination == "notion",
            )
        )

        if notion_delivery and notion_delivery.status == "published":
            notion_url = notion_delivery.external_url

    return deliver_to_destination(
        db,
        report,
        destination,
        notion_url=notion_url,
        retry=True,
        confirm_ambiguous_retry=confirm_ambiguous_retry,
    )


def get_report_deliveries(db, report_id: int) -> list[dict]:
    deliveries = db.scalars(
        select(ReportDelivery)
        .where(ReportDelivery.report_id == report_id)
        .order_by(ReportDelivery.id)
    ).all()

    return [delivery_to_dict(delivery) for delivery in deliveries]
