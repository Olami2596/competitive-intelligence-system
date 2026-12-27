import os

from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class IntelligenceSettings:
    gemini_api_key: str | None
    groq_api_key: str | None

    gemini_model: str
    groq_model: str

    temperature: float


def get_settings() -> IntelligenceSettings:
    """
    Load provider settings from environment variables.

    API keys are never given hard-coded defaults.
    """
    return IntelligenceSettings(
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        gemini_model=os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash-lite",
        ),
        groq_model=os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b",
        ),
        temperature=float(os.getenv("INTELLIGENCE_TEMPERATURE", "0.1")),
    )
