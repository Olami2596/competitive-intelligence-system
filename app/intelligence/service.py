import logging

from app.intelligence.preprocessing import (
    prepare_analysis_input,
    deduplicate_prepared_inputs,
)

from app.intelligence.prompts import PROMPT_VERSION

from app.intelligence.analysis import (
    analyze_prepared_input,
)

from app.intelligence.repository import (
    build_fallback_input_hash,
    get_analysis_candidates,
    save_analysis,
)

logger = logging.getLogger(__name__)


def run_intelligence_analysis(
    db,
    competitor_name: str | None = None,
    limit: int = 20,
) -> dict:
    """
    Run competitive intelligence analysis against eligible
    database changes.

    Processing stages:
    1. Retrieve eligible changes.
    2. Prepare and score page content.
    3. Skip irrelevant content.
    4. Deduplicate identical inputs in this batch.
    5. Analyse unique inputs with Gemini/Groq.
    6. Verify evidence.
    7. Persist results.
    """
    candidates = get_analysis_candidates(
        db=db,
        competitor_name=competitor_name,
        limit=limit,
    )

    results = {
        "competitor_name": competitor_name,
        "candidates_found": len(candidates),
        "analysed": 0,
        "skipped": 0,
        "failed": 0,
        "duplicates": 0,
        "analyses": [],
    }

    prepared_items = []

    # Stage 1: Preprocessing and relevance filtering.
    for candidate in candidates:
        change = candidate["change"]
        page = candidate["page"]
        competitor = candidate["competitor"]
        current = candidate["current_snapshot"]
        previous = candidate["previous_snapshot"]

        prepared, skip_reason = prepare_analysis_input(
            competitor_name=competitor.name,
            url=page.url,
            category=page.category or "other",
            change_type=change.change_type,
            previous_snapshot=previous,
            current_snapshot=current,
        )

        if prepared is None:
            input_hash = build_fallback_input_hash(
                competitor_name=competitor.name,
                url=page.url,
                change_type=change.change_type,
                snapshot=current,
            )

            analysis = save_analysis(
                db=db,
                content_change_id=change.id,
                input_hash=input_hash,
                prompt_version=PROMPT_VERSION,
                status="skipped",
                error_message=skip_reason,
            )

            results["skipped"] += 1

            results["analyses"].append(
                {
                    "analysis_id": analysis.id,
                    "content_change_id": change.id,
                    "status": "skipped",
                    "reason": skip_reason,
                }
            )

            continue

        prepared_items.append(
            {
                "candidate": candidate,
                "prepared": prepared,
            }
        )

    # Stage 2: Deduplication.
    unique_prepared, duplicates = deduplicate_prepared_inputs(
        [item["prepared"] for item in prepared_items]
    )

    unique_hashes = {item.content_fingerprint for item in unique_prepared}

    unique_items = [
        item
        for item in prepared_items
        if item["prepared"].content_fingerprint in unique_hashes
    ]

    # Each fingerprint is processed only once in this batch.
    processed_fingerprints = set()

    for item in unique_items:
        candidate = item["candidate"]
        prepared = item["prepared"]

        change = candidate["change"]

        if prepared.content_fingerprint in processed_fingerprints:
            reason = "Duplicate content in the current analysis batch."

            analysis = save_analysis(
                db=db,
                content_change_id=change.id,
                input_hash=prepared.input_hash,
                prompt_version=PROMPT_VERSION,
                status="skipped",
                error_message=reason,
            )

            results["skipped"] += 1
            results["duplicates"] += 1

            results["analyses"].append(
                {
                    "analysis_id": analysis.id,
                    "content_change_id": change.id,
                    "status": "skipped",
                    "reason": reason,
                }
            )

            continue

        processed_fingerprints.add(prepared.content_fingerprint)

        # Stage 3: AI analysis and persistence.
        try:
            provider_result = analyze_prepared_input(
                prepared=prepared,
            )

            analysis = save_analysis(
                db=db,
                content_change_id=change.id,
                input_hash=prepared.input_hash,
                prompt_version=PROMPT_VERSION,
                status="completed",
                provider=provider_result.provider,
                model=provider_result.model,
                summary=provider_result.extraction.summary,
                overall_significance=(provider_result.extraction.overall_significance),
                prompt_tokens=provider_result.prompt_tokens,
                completion_tokens=provider_result.completion_tokens,
                extraction=provider_result.extraction,
            )

            results["analysed"] += 1

            results["analyses"].append(
                {
                    "analysis_id": analysis.id,
                    "content_change_id": change.id,
                    "status": "completed",
                    "provider": provider_result.provider,
                    "model": provider_result.model,
                    "findings_count": len(provider_result.extraction.findings),
                }
            )

        except Exception as exc:
            logger.exception(
                "Intelligence analysis failed for change %s.",
                change.id,
            )

            try:
                analysis = save_analysis(
                    db=db,
                    content_change_id=change.id,
                    input_hash=prepared.input_hash,
                    prompt_version=PROMPT_VERSION,
                    status="failed",
                    error_message=(f"{type(exc).__name__}: {str(exc)[:1000]}"),
                )

                analysis_id = analysis.id

            except Exception:
                db.rollback()
                logger.exception(
                    "Could not persist failed analysis for change %s.",
                    change.id,
                )
                analysis_id = None

            results["failed"] += 1

            results["analyses"].append(
                {
                    "analysis_id": analysis_id,
                    "content_change_id": change.id,
                    "status": "failed",
                    "error": type(exc).__name__,
                }
            )

    return results
