from app.intelligence.preprocessing import (
    normalize_text,
    prepare_analysis_input,
    deduplicate_prepared_inputs,
)


def make_snapshot(
    content="Our new pricing plan costs $29 per month.",
    title="Pricing",
    status_code=200,
):
    return {
        "title": title,
        "description": "Learn about our plans.",
        "headings": ["Plans and pricing"],
        "content": content,
        "keywords_found": ["pricing"],
        "status_code": status_code,
    }


def test_normalize_text_removes_duplicate_paragraphs():
    text = "New pricing plan.\n\n" "New pricing plan.\n\n" "Our subscription costs $29."

    result = normalize_text(text)

    assert result.count("New pricing plan.") == 1
    assert "Our subscription costs $29." in result


def test_prepare_relevant_pricing_content():
    prepared, reason = prepare_analysis_input(
        competitor_name="Example Competitor",
        url="https://example.com/pricing",
        category="pricing",
        change_type="modified",
        previous_snapshot=make_snapshot(
            content="Our old subscription costs $19 per month."
        ),
        current_snapshot=make_snapshot(
            content=(
                "Our new subscription costs $29 per month. "
                "Customers can also choose an annual subscription plan. "
                "The new plan includes additional features and support."
            )
        ),
    )

    assert reason is None
    assert prepared is not None
    assert prepared.relevance_score >= 2.0
    assert "pricing" in prepared.matched_signals
    assert len(prepared.input_hash) == 64
    assert len(prepared.content_fingerprint) == 64


def test_skip_irrelevant_short_content():
    prepared, reason = prepare_analysis_input(
        competitor_name="Example Competitor",
        url="https://example.com/random",
        category="other",
        change_type="modified",
        previous_snapshot=None,
        current_snapshot=make_snapshot(content="Short text."),
    )

    assert prepared is None
    assert reason is not None
    assert "insufficient text" in reason


def test_skip_unsuccessful_http_status():
    prepared, reason = prepare_analysis_input(
        competitor_name="Example Competitor",
        url="https://example.com/pricing",
        category="pricing",
        change_type="modified",
        previous_snapshot=None,
        current_snapshot=make_snapshot(
            content="Our subscription costs $29 per month. " * 10,
            status_code=500,
        ),
    )

    assert prepared is None
    assert "HTTP status" in reason


def test_skip_ineligible_change_type():
    prepared, reason = prepare_analysis_input(
        competitor_name="Example Competitor",
        url="https://example.com/pricing",
        category="pricing",
        change_type="potentially_removed",
        previous_snapshot=None,
        current_snapshot=make_snapshot(
            content="Our subscription costs $29 per month. " * 10,
        ),
    )

    assert prepared is None
    assert "not eligible" in reason


def test_input_hash_is_deterministic():
    arguments = {
        "competitor_name": "Example Competitor",
        "url": "https://example.com/pricing",
        "category": "pricing",
        "change_type": "modified",
        "previous_snapshot": make_snapshot(content="Old plan costs $19."),
        "current_snapshot": make_snapshot(
            content=(
                "Our new subscription plan costs $29 per month. "
                "Customers receive access to additional features. "
                "Annual subscribers receive discounted pricing."
            )
        ),
    }

    first, first_reason = prepare_analysis_input(**arguments)
    second, second_reason = prepare_analysis_input(**arguments)

    assert first_reason is None
    assert second_reason is None

    assert first.input_hash == second.input_hash


def test_deduplicate_identical_prepared_content():
    snapshot = make_snapshot(content="Our new subscription costs $29 per month. " * 10)

    first, _ = prepare_analysis_input(
        competitor_name="Example Competitor",
        url="https://example.com/pricing",
        category="pricing",
        change_type="modified",
        previous_snapshot=None,
        current_snapshot=snapshot,
    )

    second, _ = prepare_analysis_input(
        competitor_name="Example Competitor",
        url="https://example.com/pricing-copy",
        category="pricing",
        change_type="modified",
        previous_snapshot=None,
        current_snapshot=snapshot,
    )

    unique, duplicates = deduplicate_prepared_inputs([first, second])

    assert len(unique) == 1
    assert len(duplicates) == 1
    assert duplicates[0].original_url == "https://example.com/pricing"
    assert duplicates[0].duplicate_url == "https://example.com/pricing-copy"
