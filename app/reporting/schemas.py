from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_key: str
    report_type: str
    title: str
    period_start: datetime
    period_end: datetime
    report_timezone: str
    status: str
    executive_summary: str
    content_markdown: str
    metrics: dict[str, Any]
    generated_at: datetime

    @field_validator(
        "period_start",
        "period_end",
        "generated_at",
        mode="before",
    )
    @classmethod
    def ensure_utc_timezone(cls, value):
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value


class ReportGenerationResponse(BaseModel):
    report: ReportResponse
    already_exists: bool
