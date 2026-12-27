import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.intelligence.config import get_settings
from app.intelligence.providers import (
    generate_with_gemini,
    generate_with_groq,
)

settings = get_settings()

PROMPT = """
Return a JSON response following the required schema.

For this connectivity test:
- summary: "Provider connectivity test completed successfully."
- overall_significance: "low"
- findings: []

Do not add any findings.
This is only a provider connectivity test.
"""


def check_provider(name, api_key, provider_function):
    print(f"\nChecking {name}...")

    if not api_key:
        print(f"SKIPPED: {name} API key is not configured.")
        return False

    try:
        result = provider_function(
            prompt=PROMPT,
            settings=settings,
        )

        print("SUCCESS")
        print(f"Provider: {result.provider}")
        print(f"Model: {result.model}")
        print(f"Summary: {result.extraction.summary}")
        print(f"Prompt tokens: {result.prompt_tokens}")
        print(f"Completion tokens: {result.completion_tokens}")

        return True

    except Exception as exc:
        print("FAILED")
        print(f"Error type: {type(exc).__name__}")
        print(f"Error: {str(exc)[:500]}")

        return False


if __name__ == "__main__":
    gemini_ok = check_provider(
        name="Gemini",
        api_key=settings.gemini_api_key,
        provider_function=generate_with_gemini,
    )

    groq_ok = check_provider(
        name="Groq",
        api_key=settings.groq_api_key,
        provider_function=generate_with_groq,
    )

    print("\n" + "=" * 45)
    print("LIVE PROVIDER CHECK SUMMARY")
    print("=" * 45)

    print(f"Gemini: {'PASS' if gemini_ok else 'FAIL/SKIPPED'}")
    print(f"Groq: {'PASS' if groq_ok else 'FAIL/SKIPPED'}")

    if gemini_ok and groq_ok:
        print("\nBoth providers are operational.")
    else:
        print("\nAt least one provider needs attention.")
