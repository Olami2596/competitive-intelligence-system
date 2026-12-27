import json
from pathlib import Path

from app.crawler.models import CompetitorConfig

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CONFIG_FILE = PROJECT_ROOT / "config" / "competitors.json"


def load_competitors() -> list[CompetitorConfig]:
    """
    Load and validate competitor configurations.
    """

    if not CONFIG_FILE.exists():
        raise FileNotFoundError(f"Competitor configuration not found: {CONFIG_FILE}")

    with open(CONFIG_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    competitors = [CompetitorConfig.model_validate(item) for item in data]

    names = [competitor.name.casefold() for competitor in competitors]

    if len(names) != len(set(names)):
        raise ValueError("Duplicate competitor names found.")

    return competitors
