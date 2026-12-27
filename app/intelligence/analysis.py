import re

from app.intelligence.config import IntelligenceSettings

from app.intelligence.preprocessing import (
    PreparedAnalysisInput,
    normalize_text,
)

from app.intelligence.prompts import (
    PROMPT_VERSION,
    build_analysis_prompt,
)

from app.intelligence.providers import (
    analyze_with_fallback,
)

from app.intelligence.schemas import (
    IntelligenceExtraction,
    ProviderResult,
)


class EvidenceValidationError(ValueError):
    """Raised when a finding contains unsupported evidence."""


def _normalize_evidence_text(value: str) -> str:
    """
    Normalize text for evidence comparison.

    This allows harmless whitespace and capitalization
    differences while retaining the actual wording.
    """
    normalized = normalize_text(value)

    normalized = re.sub(
        r"\s+",
        " ",
        normalized,
    )

    return normalized.strip().casefold()


def validate_evidence(
    extraction: IntelligenceExtraction,
    prepared: PreparedAnalysisInput,
) -> None:
    """
    Ensure every finding's evidence exists in the current
    source snapshot.

    This is a deterministic verification step, not an LLM
    judgment.
    """
    current_content = prepared.current_snapshot.get(
        "content",
        "",
    )

    normalized_content = _normalize_evidence_text(current_content)

    for index, finding in enumerate(
        extraction.findings,
        start=1,
    ):
        evidence = _normalize_evidence_text(finding.evidence)

        if not evidence:
            raise EvidenceValidationError(f"Finding {index} has empty evidence.")

        if evidence not in normalized_content:
            raise EvidenceValidationError(
                f"Finding {index} contains evidence that "
                f"cannot be found in the current source content."
            )


def _validate_provider_result(
    result: ProviderResult,
    prepared: PreparedAnalysisInput,
) -> None:
    """Validate the evidence returned by an AI provider."""
    validate_evidence(
        extraction=result.extraction,
        prepared=prepared,
    )


def analyze_prepared_input(
    prepared: PreparedAnalysisInput,
    settings: IntelligenceSettings | None = None,
) -> ProviderResult:
    """
    Execute a complete intelligence analysis.

    Steps:
    1. Build the analysis prompt.
    2. Attempt Gemini.
    3. Fall back to Groq when necessary.
    4. Validate the evidence against the source snapshot.
    5. Return the validated provider result.

    Evidence validation is performed inside the fallback
    process, so invalid Gemini evidence can trigger Groq.
    """

    prompt = build_analysis_prompt(prepared)

    result = analyze_with_fallback(
        prompt=prompt,
        settings=settings,
        validator=lambda provider_result: (
            _validate_provider_result(
                provider_result,
                prepared,
            )
        ),
    )

    return result
