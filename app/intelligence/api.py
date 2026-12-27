from fastapi import APIRouter, Depends, HTTPException, Query

from sqlalchemy.orm import Session

from app.database.connection import get_db

from app.intelligence.repository import (
    get_analysis_by_id,
    get_competitor_analyses,
)

from app.intelligence.service import (
    run_intelligence_analysis,
)

router = APIRouter(
    prefix="/intelligence",
    tags=["Competitive Intelligence"],
)


@router.post("/analyze")
def analyze_competitors(
    competitor_name: str | None = None,
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """
    Analyse new and modified competitor page changes.

    When competitor_name is omitted, eligible changes from
    all competitors are considered.
    """
    try:
        return run_intelligence_analysis(
            db=db,
            competitor_name=competitor_name,
            limit=limit,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                "The intelligence analysis operation failed: " f"{type(exc).__name__}"
            ),
        )


@router.get("/competitors/{competitor_name}")
def get_competitor_intelligence(
    competitor_name: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Retrieve intelligence reports for one competitor."""
    analyses = get_competitor_analyses(
        db=db,
        competitor_name=competitor_name,
        limit=limit,
    )

    return {
        "competitor_name": competitor_name,
        "total_analyses": len(analyses),
        "analyses": [
            {
                "id": analysis.id,
                "content_change_id": analysis.content_change_id,
                "status": analysis.status,
                "provider": analysis.provider,
                "model": analysis.model,
                "summary": analysis.summary,
                "overall_significance": (analysis.overall_significance),
                "prompt_tokens": analysis.prompt_tokens,
                "completion_tokens": analysis.completion_tokens,
                "analyzed_at": analysis.analyzed_at,
                "findings": [
                    {
                        "id": finding.id,
                        "category": finding.category,
                        "title": finding.title,
                        "factual_statement": (finding.factual_statement),
                        "evidence": finding.evidence,
                        "source_url": finding.source_url,
                        "inference": finding.inference,
                        "business_implication": (finding.business_implication),
                        "recommended_action": (finding.recommended_action),
                        "confidence": finding.confidence,
                        "priority": finding.priority,
                    }
                    for finding in analysis.findings
                ],
            }
            for analysis in analyses
        ],
    }


@router.get("/analyses/{analysis_id}")
def get_intelligence_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
):
    """Retrieve one intelligence analysis and its findings."""
    analysis = get_analysis_by_id(
        db=db,
        analysis_id=analysis_id,
    )

    if analysis is None:
        raise HTTPException(
            status_code=404,
            detail="Intelligence analysis not found.",
        )

    return {
        "id": analysis.id,
        "content_change_id": analysis.content_change_id,
        "status": analysis.status,
        "provider": analysis.provider,
        "model": analysis.model,
        "input_hash": analysis.input_hash,
        "prompt_version": analysis.prompt_version,
        "summary": analysis.summary,
        "overall_significance": analysis.overall_significance,
        "prompt_tokens": analysis.prompt_tokens,
        "completion_tokens": analysis.completion_tokens,
        "error_message": analysis.error_message,
        "analyzed_at": analysis.analyzed_at,
        "findings": [
            {
                "id": finding.id,
                "category": finding.category,
                "title": finding.title,
                "factual_statement": finding.factual_statement,
                "evidence": finding.evidence,
                "source_url": finding.source_url,
                "inference": finding.inference,
                "business_implication": (finding.business_implication),
                "recommended_action": finding.recommended_action,
                "confidence": finding.confidence,
                "priority": finding.priority,
            }
            for finding in analysis.findings
        ],
    }
