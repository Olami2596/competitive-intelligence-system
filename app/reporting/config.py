import os

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

load_dotenv()


def get_report_timezone() -> ZoneInfo:
    """
    Return the configured reporting timezone.

    Defaults to Africa/Lagos, but can be changed through
    REPORT_TIMEZONE without modifying application code.
    """

    timezone_name = os.getenv(
        "REPORT_TIMEZONE",
        "Africa/Lagos",
    )

    try:
        return ZoneInfo(timezone_name)

    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Invalid REPORT_TIMEZONE: {timezone_name}") from exc
