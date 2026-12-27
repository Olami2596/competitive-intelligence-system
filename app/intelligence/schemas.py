from typing import Literal

from pydantic import BaseModel, Field, ConfigDict

FindingCategory = Literal[
    "pricing_change",
    "product_launch",
    "feature_update",
    "hiring_signal",
    "marketing_theme",
    "strategic_development",
    "other",
]

Priority = Literal[
    "low",
    "medium",
    "high",
    "critical",
]

Significance = Literal[
    "low",
    "medium",
    "high",
]


class IntelligenceFindingOutput(BaseModel):

    model_config = ConfigDict(extra="forbid")

    category: FindingCategory

    title: str = Field(
        min_length=3,
        max_length=180,
    )

    factual_statement: str = Field(
        min_length=10,
        max_length=1500,
    )

    evidence: str = Field(
        min_length=8,
        max_length=1000,
    )

    inference: str = Field(
        default="",
        max_length=1500,
    )

    business_implication: str = Field(
        default="",
        max_length=1500,
    )

    recommended_action: str = Field(
        default="",
        max_length=1500,
    )

    confidence: float = Field(
        ge=0.0,
        le=1.0,
    )

    priority: Priority = "medium"


class IntelligenceExtraction(BaseModel):

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(
        min_length=5,
        max_length=2500,
    )

    overall_significance: Significance

    findings: list[IntelligenceFindingOutput] = Field(
        default_factory=list,
        max_length=20,
    )


class ProviderResult(BaseModel):

    extraction: IntelligenceExtraction

    provider: Literal[
        "gemini",
        "groq",
    ]

    model: str

    prompt_tokens: int | None = None

    completion_tokens: int | None = None
