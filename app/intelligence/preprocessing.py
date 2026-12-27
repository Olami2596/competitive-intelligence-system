import hashlib
import html
import json
import math
import re
import unicodedata

from dataclasses import dataclass
from typing import Any

# Increment this whenever the preprocessing logic changes
# in a way that affects the content sent to the AI.
PREPROCESSING_VERSION = "1.0"

# Content and processing limits
MAX_SNAPSHOT_CONTENT_CHARS = 8_000
MIN_CONTENT_CHARS = 100
MIN_RELEVANCE_SCORE = 2.0

# Rough estimate: 1 token is approximately 4 characters.
CHARS_PER_TOKEN = 4


# Signals that may indicate meaningful competitive activity.
SIGNAL_GROUPS = {
    "pricing": [
        "pricing",
        "price",
        "subscription",
        "monthly plan",
        "annual plan",
        "free trial",
        "per month",
        "per year",
        "billing",
        "discount",
        "enterprise plan",
    ],
    "product": [
        "new product",
        "product launch",
        "launching",
        "now available",
        "introducing",
        "new release",
        "product update",
    ],
    "features": [
        "new feature",
        "feature update",
        "integration",
        "api",
        "automation",
        "dashboard",
        "analytics",
        "functionality",
    ],
    "hiring": [
        "we are hiring",
        "open position",
        "job opening",
        "careers",
        "join our team",
        "job opportunity",
        "vacancy",
    ],
    "partnerships": [
        "partnership",
        "partnered with",
        "strategic alliance",
        "collaboration",
        "acquisition",
        "acquired",
        "merger",
    ],
    "marketing": [
        "campaign",
        "customer success",
        "case study",
        "customer story",
        "webinar",
        "event",
        "testimonial",
    ],
    "expansion": [
        "new market",
        "expansion",
        "global expansion",
        "new region",
        "international",
        "new office",
    ],
}


# Categories that are more likely to contain useful
# competitive intelligence.
CATEGORY_WEIGHTS = {
    "pricing": 3.0,
    "product": 2.5,
    "features": 2.5,
    "careers": 2.0,
    "jobs": 2.0,
    "blog": 1.0,
    "news": 1.5,
    "homepage": 0.5,
}


@dataclass
class PreparedAnalysisInput:
    competitor_name: str
    url: str
    category: str
    change_type: str

    previous_snapshot: dict[str, Any] | None
    current_snapshot: dict[str, Any]

    relevance_score: float
    matched_signals: list[str]

    input_hash: str
    content_fingerprint: str

    estimated_input_tokens: int

    def to_dict(self) -> dict[str, Any]:
        """Return a serializable representation of the input."""
        return {
            "competitor_name": self.competitor_name,
            "url": self.url,
            "category": self.category,
            "change_type": self.change_type,
            "previous_snapshot": self.previous_snapshot,
            "current_snapshot": self.current_snapshot,
            "relevance_score": self.relevance_score,
            "matched_signals": self.matched_signals,
            "input_hash": self.input_hash,
            "content_fingerprint": self.content_fingerprint,
            "estimated_input_tokens": self.estimated_input_tokens,
        }


@dataclass
class DuplicateContent:
    original_url: str
    duplicate_url: str
    content_fingerprint: str


def _get_value(obj: Any, key: str, default: Any = None) -> Any:
    """Read a field from either a dictionary or ORM object."""
    if obj is None:
        return default

    if isinstance(obj, dict):
        return obj.get(key, default)

    return getattr(obj, key, default)


def normalize_text(value: Any) -> str:
    """
    Normalize text without changing its underlying meaning.

    Operations:
    - Decode HTML entities.
    - Normalize Unicode.
    - Normalize whitespace.
    - Remove repeated paragraphs.
    """
    if value is None:
        return ""

    text = html.unescape(str(value))

    text = unicodedata.normalize("NFKC", text)

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    text = re.sub(r"[ \t]+", " ", text)

    paragraphs = re.split(r"\n\s*\n", text)

    cleaned_paragraphs = []
    seen_paragraphs = set()

    for paragraph in paragraphs:
        paragraph = re.sub(r"\s+", " ", paragraph).strip()

        if not paragraph:
            continue

        normalized = paragraph.casefold()

        if normalized in seen_paragraphs:
            continue

        seen_paragraphs.add(normalized)
        cleaned_paragraphs.append(paragraph)

    return "\n\n".join(cleaned_paragraphs).strip()


def truncate_text(
    text: str,
    max_chars: int = MAX_SNAPSHOT_CONTENT_CHARS,
) -> str:
    """Limit text length while preserving a clear truncation marker."""
    if len(text) <= max_chars:
        return text

    marker = "\n\n[Content truncated]"

    available_chars = max_chars - len(marker)

    if available_chars <= 0:
        return text[:max_chars]

    return text[:available_chars].rstrip() + marker


def prepare_snapshot(snapshot: Any) -> dict[str, Any] | None:
    """
    Convert a database snapshot into a clean, limited structure.
    """
    if snapshot is None:
        return None

    headings = _get_value(snapshot, "headings", [])

    if not isinstance(headings, list):
        headings = []

    keywords = _get_value(snapshot, "keywords_found", [])

    if not isinstance(keywords, list):
        keywords = []

    return {
        "title": normalize_text(_get_value(snapshot, "title")),
        "description": normalize_text(_get_value(snapshot, "description")),
        "headings": [normalize_text(item) for item in headings if normalize_text(item)],
        "content": truncate_text(normalize_text(_get_value(snapshot, "content"))),
        "keywords_found": [
            normalize_text(item) for item in keywords if normalize_text(item)
        ],
        "status_code": _get_value(snapshot, "status_code"),
    }


def calculate_relevance(
    category: str,
    current_snapshot: dict[str, Any],
    previous_snapshot: dict[str, Any] | None = None,
) -> tuple[float, list[str]]:
    """
    Score how relevant a page change is to competitive intelligence.

    Category weight provides a starting score.
    Signal groups provide additional evidence.
    """
    category_key = (category or "").strip().casefold()

    score = CATEGORY_WEIGHTS.get(category_key, 0.0)

    current_text = " ".join(
        [
            current_snapshot.get("title", ""),
            current_snapshot.get("description", ""),
            " ".join(current_snapshot.get("headings", [])),
            current_snapshot.get("content", ""),
        ]
    )

    previous_text = ""

    if previous_snapshot:
        previous_text = " ".join(
            [
                previous_snapshot.get("title", ""),
                previous_snapshot.get("description", ""),
                " ".join(previous_snapshot.get("headings", [])),
                previous_snapshot.get("content", ""),
            ]
        )

    combined_text = f"{previous_text} {current_text}".casefold()

    matched_signals = []

    for signal_group, phrases in SIGNAL_GROUPS.items():
        if any(phrase in combined_text for phrase in phrases):
            matched_signals.append(signal_group)
            score += 1.0

    return round(score, 2), matched_signals


def _stable_hash(payload: dict[str, Any]) -> str:
    """
    Generate a deterministic SHA-256 hash from structured data.
    """
    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def build_input_hash(
    competitor_name: str,
    url: str,
    category: str,
    change_type: str,
    previous_snapshot: dict[str, Any] | None,
    current_snapshot: dict[str, Any],
) -> str:
    """
    Hash the exact prepared input.

    The URL is included because two different pages may contain
    similar information but represent different sources.
    """
    payload = {
        "preprocessing_version": PREPROCESSING_VERSION,
        "competitor_name": competitor_name,
        "url": url,
        "category": category,
        "change_type": change_type,
        "previous_snapshot": previous_snapshot,
        "current_snapshot": current_snapshot,
    }

    return _stable_hash(payload)


def build_content_fingerprint(
    competitor_name: str,
    category: str,
    previous_snapshot: dict[str, Any] | None,
    current_snapshot: dict[str, Any],
) -> str:
    """
    Identify identical prepared content across different URLs.

    Unlike input_hash, this deliberately excludes the URL.
    This helps detect duplicate pages within one analysis batch.
    """
    payload = {
        "competitor_name": competitor_name,
        "category": category,
        "previous_snapshot": previous_snapshot,
        "current_snapshot": current_snapshot,
    }

    return _stable_hash(payload)


def prepare_analysis_input(
    competitor_name: str,
    url: str,
    category: str,
    change_type: str,
    previous_snapshot: Any,
    current_snapshot: Any,
) -> tuple[PreparedAnalysisInput | None, str | None]:
    """
    Prepare one detected competitor change for AI analysis.

    Returns:
        (prepared_input, None) when suitable for analysis.

        (None, reason) when the content should be skipped.
    """
    if change_type not in {"new", "modified"}:
        return None, "Change type is not eligible for AI analysis."

    if current_snapshot is None:
        return None, "No current snapshot is available."

    current = prepare_snapshot(current_snapshot)
    previous = prepare_snapshot(previous_snapshot)

    status_code = current.get("status_code")

    if status_code is not None:
        if not 200 <= status_code < 400:
            return None, f"Unsuccessful HTTP status: {status_code}"

    content = current.get("content", "")

    if len(content.strip()) < MIN_CONTENT_CHARS:
        return None, "Current page contains insufficient text."

    relevance_score, matched_signals = calculate_relevance(
        category=category,
        current_snapshot=current,
        previous_snapshot=previous,
    )

    if relevance_score < MIN_RELEVANCE_SCORE:
        return None, (
            f"Relevance score {relevance_score} is below "
            f"the minimum threshold {MIN_RELEVANCE_SCORE}."
        )

    input_hash = build_input_hash(
        competitor_name=competitor_name,
        url=url,
        category=category,
        change_type=change_type,
        previous_snapshot=previous,
        current_snapshot=current,
    )

    content_fingerprint = build_content_fingerprint(
        competitor_name=competitor_name,
        category=category,
        previous_snapshot=previous,
        current_snapshot=current,
    )

    total_chars = len(json.dumps(previous or {}, ensure_ascii=False)) + len(
        json.dumps(current, ensure_ascii=False)
    )

    estimated_tokens = math.ceil(total_chars / CHARS_PER_TOKEN)

    prepared = PreparedAnalysisInput(
        competitor_name=competitor_name,
        url=url,
        category=category,
        change_type=change_type,
        previous_snapshot=previous,
        current_snapshot=current,
        relevance_score=relevance_score,
        matched_signals=matched_signals,
        input_hash=input_hash,
        content_fingerprint=content_fingerprint,
        estimated_input_tokens=estimated_tokens,
    )

    return prepared, None


def deduplicate_prepared_inputs(
    prepared_inputs: list[PreparedAnalysisInput],
) -> tuple[list[PreparedAnalysisInput], list[DuplicateContent]]:
    """
    Remove identical content from a single processing batch.

    The first occurrence is retained. Later occurrences with
    the same fingerprint are reported as duplicates.
    """
    seen: dict[str, str] = {}

    unique_inputs = []
    duplicates = []

    for item in prepared_inputs:
        fingerprint = item.content_fingerprint

        if fingerprint in seen:
            duplicates.append(
                DuplicateContent(
                    original_url=seen[fingerprint],
                    duplicate_url=item.url,
                    content_fingerprint=fingerprint,
                )
            )
            continue

        seen[fingerprint] = item.url
        unique_inputs.append(item)

    return unique_inputs, duplicates
