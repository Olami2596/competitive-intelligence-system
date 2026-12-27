import logging

from typing import Callable

from pydantic import ValidationError

from app.intelligence.config import (
    IntelligenceSettings,
    get_settings,
)

from app.intelligence.schemas import (
    IntelligenceExtraction,
    ProviderResult,
)

logger = logging.getLogger(__name__)


class ProviderExecutionError(Exception):
    """Raised when all configured AI providers fail."""


# Simplified JSON schema for Gemini structured output.
# Strict validation is still performed by Pydantic afterwards.
GEMINI_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "summary": {
            "type": "STRING",
        },
        "overall_significance": {
            "type": "STRING",
            "enum": ["low", "medium", "high"],
        },
        "findings": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "category": {
                        "type": "STRING",
                        "enum": [
                            "pricing_change",
                            "product_launch",
                            "feature_update",
                            "hiring_signal",
                            "marketing_theme",
                            "strategic_development",
                            "other",
                        ],
                    },
                    "title": {
                        "type": "STRING",
                    },
                    "factual_statement": {
                        "type": "STRING",
                    },
                    "evidence": {
                        "type": "STRING",
                    },
                    "inference": {
                        "type": "STRING",
                    },
                    "business_implication": {
                        "type": "STRING",
                    },
                    "recommended_action": {
                        "type": "STRING",
                    },
                    "confidence": {
                        "type": "NUMBER",
                    },
                    "priority": {
                        "type": "STRING",
                        "enum": [
                            "low",
                            "medium",
                            "high",
                            "critical",
                        ],
                    },
                },
                "required": [
                    "category",
                    "title",
                    "factual_statement",
                    "evidence",
                    "confidence",
                ],
            },
        },
    },
    "required": [
        "summary",
        "overall_significance",
        "findings",
    ],
}


def _extract_token_usage(
    usage: object | None,
    prompt_attribute: str,
    completion_attribute: str,
) -> tuple[int | None, int | None]:
    """Safely read token usage from provider response metadata."""

    if usage is None:
        return None, None

    prompt_tokens = getattr(
        usage,
        prompt_attribute,
        None,
    )

    completion_tokens = getattr(
        usage,
        completion_attribute,
        None,
    )

    return prompt_tokens, completion_tokens


def _parse_extraction(response_text: str) -> IntelligenceExtraction:
    """
    Parse and validate provider output.

    Invalid JSON or invalid Pydantic fields cause the provider
    attempt to fail, allowing the fallback provider to run.
    """

    if not response_text or not response_text.strip():
        raise ValueError("Provider returned an empty response.")

    return IntelligenceExtraction.model_validate_json(response_text)


def generate_with_gemini(
    prompt: str,
    settings: IntelligenceSettings | None = None,
) -> ProviderResult:
    """
    Generate structured intelligence using Gemini.
    """

    settings = settings or get_settings()

    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is not configured.")

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=settings.gemini_api_key,
    )

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=settings.temperature,
            response_mime_type="application/json",
            response_json_schema=GEMINI_RESPONSE_SCHEMA,
        ),
    )

    response_text = response.text

    extraction = _parse_extraction(response_text)

    prompt_tokens, completion_tokens = _extract_token_usage(
        getattr(response, "usage_metadata", None),
        "prompt_token_count",
        "candidates_token_count",
    )

    return ProviderResult(
        extraction=extraction,
        provider="gemini",
        model=settings.gemini_model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def generate_with_groq(
    prompt: str,
    settings: IntelligenceSettings | None = None,
) -> ProviderResult:
    """
    Generate structured intelligence using Groq.
    """

    settings = settings or get_settings()

    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is not configured.")

    from groq import Groq

    client = Groq(
        api_key=settings.groq_api_key,
    )

    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a competitive intelligence analyst. "
                    "Return valid JSON that follows the requested "
                    "analysis schema. Do not invent evidence."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        response_format={
            "type": "json_object",
        },
        temperature=settings.temperature,
    )

    response_text = completion.choices[0].message.content

    extraction = _parse_extraction(response_text)

    prompt_tokens, completion_tokens = _extract_token_usage(
        getattr(completion, "usage", None),
        "prompt_tokens",
        "completion_tokens",
    )

    return ProviderResult(
        extraction=extraction,
        provider="groq",
        model=settings.groq_model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def analyze_with_fallback(
    prompt: str,
    settings: IntelligenceSettings | None = None,
    validator: Callable[[ProviderResult], None] | None = None,
) -> ProviderResult:
    """
    Try Gemini first, then Groq if Gemini fails.

    An optional validator can enforce additional business
    rules, including evidence verification.

    If a provider returns a structurally valid response
    that fails the validator, the next provider is attempted.
    """

    settings = settings or get_settings()

    failures: list[str] = []

    providers: list[tuple[str, Callable]] = [
        ("gemini", generate_with_gemini),
        ("groq", generate_with_groq),
    ]

    for provider_name, provider_function in providers:
        try:
            result = provider_function(
                prompt,
                settings,
            )

            if validator is not None:
                validator(result)

            logger.info(
                "Intelligence generation succeeded using %s.",
                provider_name,
            )

            return result

        except Exception as exc:
            error_message = (
                f"{provider_name}: " f"{type(exc).__name__}: {str(exc)[:500]}"
            )

            failures.append(error_message)

            logger.warning(
                "Intelligence provider %s failed: %s",
                provider_name,
                error_message,
            )

    raise ProviderExecutionError(
        "All intelligence providers failed. " + " | ".join(failures)
    )
