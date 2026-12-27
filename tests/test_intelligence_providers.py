import pytest

from app.intelligence import providers

from app.intelligence.config import IntelligenceSettings

from app.intelligence.providers import (
    ProviderExecutionError,
)

from app.intelligence.schemas import (
    IntelligenceExtraction,
    ProviderResult,
)


@pytest.fixture
def settings():
    return IntelligenceSettings(
        gemini_api_key="test-gemini-key",
        groq_api_key="test-groq-key",
        gemini_model="gemini-3.8-flash",
        groq_model="test-groq-model",
        temperature=0.1,
    )


@pytest.fixture
def successful_result():
    extraction = IntelligenceExtraction(
        summary="The competitor introduced a new pricing plan.",
        overall_significance="high",
        findings=[
            {
                "category": "pricing_change",
                "title": "New subscription pricing",
                "factual_statement": (
                    "The competitor introduced a new " "monthly subscription price."
                ),
                "evidence": ("Our new monthly subscription costs $29."),
                "inference": (
                    "The competitor may be repositioning " "its entry-level offering."
                ),
                "business_implication": ("This could increase pricing pressure."),
                "recommended_action": ("Review our entry-level pricing."),
                "confidence": 0.95,
                "priority": "high",
            }
        ],
    )

    return ProviderResult(
        extraction=extraction,
        provider="gemini",
        model="gemini-3.8-flash",
        prompt_tokens=100,
        completion_tokens=80,
    )


def test_gemini_success_avoids_groq(
    monkeypatch,
    settings,
    successful_result,
):
    def fake_gemini(prompt, provider_settings):
        return successful_result

    def fake_groq(prompt, provider_settings):
        raise AssertionError("Groq should not run when Gemini succeeds.")

    monkeypatch.setattr(
        providers,
        "generate_with_gemini",
        fake_gemini,
    )

    monkeypatch.setattr(
        providers,
        "generate_with_groq",
        fake_groq,
    )

    result = providers.analyze_with_fallback(
        "Test prompt",
        settings,
    )

    assert result.provider == "gemini"
    assert result.extraction.overall_significance == "high"


def test_groq_runs_when_gemini_fails(
    monkeypatch,
    settings,
    successful_result,
):
    def fake_gemini(prompt, provider_settings):
        raise RuntimeError("Gemini unavailable")

    def fake_groq(prompt, provider_settings):
        return successful_result.model_copy(
            update={
                "provider": "groq",
                "model": "test-groq-model",
            }
        )

    monkeypatch.setattr(
        providers,
        "generate_with_gemini",
        fake_gemini,
    )

    monkeypatch.setattr(
        providers,
        "generate_with_groq",
        fake_groq,
    )

    result = providers.analyze_with_fallback(
        "Test prompt",
        settings,
    )

    assert result.provider == "groq"
    assert result.model == "test-groq-model"


def test_error_raised_when_both_providers_fail(
    monkeypatch,
    settings,
):
    def fake_gemini(prompt, provider_settings):
        raise RuntimeError("Gemini failed")

    def fake_groq(prompt, provider_settings):
        raise RuntimeError("Groq failed")

    monkeypatch.setattr(
        providers,
        "generate_with_gemini",
        fake_gemini,
    )

    monkeypatch.setattr(
        providers,
        "generate_with_groq",
        fake_groq,
    )

    with pytest.raises(ProviderExecutionError) as exc:
        providers.analyze_with_fallback(
            "Test prompt",
            settings,
        )

    assert "gemini" in str(exc.value)
    assert "groq" in str(exc.value)


def test_groq_is_attempted_even_without_gemini_key(
    monkeypatch,
    settings,
    successful_result,
):
    settings_without_gemini = settings.__class__(
        gemini_api_key=None,
        groq_api_key="test-groq-key",
        gemini_model=settings.gemini_model,
        groq_model=settings.groq_model,
        temperature=settings.temperature,
    )

    def fake_gemini(prompt, provider_settings):
        raise ValueError("GEMINI_API_KEY is not configured.")

    def fake_groq(prompt, provider_settings):
        return successful_result.model_copy(
            update={
                "provider": "groq",
                "model": settings.groq_model,
            }
        )

    monkeypatch.setattr(
        providers,
        "generate_with_gemini",
        fake_gemini,
    )

    monkeypatch.setattr(
        providers,
        "generate_with_groq",
        fake_groq,
    )

    result = providers.analyze_with_fallback(
        "Test prompt",
        settings_without_gemini,
    )

    assert result.provider == "groq"


def test_invalid_provider_output_is_rejected():
    with pytest.raises(Exception):
        providers._parse_extraction('{"summary": "Incomplete response"}')


def test_valid_provider_output_is_accepted():
    extraction = {
        "summary": "A competitor introduced a new feature.",
        "overall_significance": "medium",
        "findings": [],
    }

    import json

    result = providers._parse_extraction(json.dumps(extraction))

    assert result.summary == ("A competitor introduced a new feature.")
    assert result.overall_significance == "medium"
    assert result.findings == []
