from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.reporting.repository import (
    get_report_by_id,
    list_reports,
)
from app.reporting.schemas import (
    ReportGenerationResponse,
    ReportResponse,
)
from app.reporting.service import generate_weekly_report
from app.reporting.delivery import (
    publish_report,
    retry_report_delivery,
    get_report_deliveries,
)

router = APIRouter(
    prefix="/reports",
    tags=["Reporting"],
)


@router.post(
    "/weekly",
    response_model=ReportGenerationResponse,
)
def create_weekly_report(
    week_of: date | None = Query(
        default=None,
        description="Any date within the week to report on.",
    ),
    db: Session = Depends(get_db),
):
    try:
        report, created = generate_weekly_report(
            db=db,
            week_of=week_of,
        )

        return {
            "report": report,
            "already_exists": not created,
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=list[ReportResponse],
)
def get_reports(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return list_reports(
        db=db,
        limit=limit,
    )


@router.get(
    "/{report_id}",
    response_model=ReportResponse,
)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
):
    report = get_report_by_id(
        db=db,
        report_id=report_id,
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    return report


@router.post("/{report_id}/publish")
def publish_existing_report(
    report_id: int,
    db: Session = Depends(get_db),
):
    report = get_report_by_id(db, report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    deliveries = publish_report(db, report)

    return {
        "report_id": report.id,
        "deliveries": deliveries,
    }


@router.post("/{report_id}/deliveries/{destination}/retry")
def retry_delivery(
    report_id: int,
    destination: str,
    confirm_ambiguous_retry: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    report = get_report_by_id(db, report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    try:
        result = retry_report_delivery(
            db,
            report,
            destination,
            confirm_ambiguous_retry=confirm_ambiguous_retry,
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc


@router.get("/{report_id}/deliveries")
def get_deliveries(
    report_id: int,
    db: Session = Depends(get_db),
):
    report = get_report_by_id(db, report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Report not found.",
        )

    return {
        "report_id": report_id,
        "deliveries": get_report_deliveries(db, report_id),
    }
