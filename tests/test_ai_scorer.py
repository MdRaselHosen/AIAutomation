import json
import pytest
from unittest.mock import MagicMock, patch
from models.lead import NormalizedLead, LeadRoute, PriorityTier
from core.ai_scorer import score_lead, _parse_and_validate
from anthropic import RateLimitError, APITimeoutError


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_normalized_lead(**kwargs) -> NormalizedLead:
    defaults = dict(
        full_name="Jordan Ellis",
        email="jordan@example.com",
        company_name="Example Corp",
        job_title="Operations Manager",
        phone="",
        company_size="11-50",
        budget_range="$5k-$15k/mo",
        message="We need to automate onboarding before headcount doubles next quarter.",
        route=LeadRoute.QUALIFIED,
        missing_fields=[],
        message_length=70,
        received_at="2024-01-01T00:00:00+00:00",
    )
    defaults.update(kwargs)
    return NormalizedLead(**defaults)


def mock_client_with_response(text: str) -> MagicMock:
    """Return a mock Anthropic client that returns `text` as the model response."""
    mock_content = MagicMock()
    mock_content.text = text

    mock_response = MagicMock()
    mock_response.content = [mock_content]

    client = MagicMock()
    client.messages.create.return_value = mock_response
    return client


VALID_AI_RESPONSE = json.dumps({
    "lead_score": 82,
    "priority_tier": "Hot",
    "intent_summary": "Wants to automate onboarding before a planned headcount expansion.",
    "suggested_opener": "Hi Jordan, sounds like you're at an exciting growth stage — we've helped teams like yours cut onboarding time significantly.",
    "red_flags": [],
})


# ── Happy path ────────────────────────────────────────────────────────────────

def test_score_lead_happy_path():
    client = mock_client_with_response(VALID_AI_RESPONSE)
    lead   = make_normalized_lead()
    result = score_lead(lead, client)

    assert result.ai_success is True
    assert result.lead_score == 82
    assert result.priority_tier == PriorityTier.HOT
    assert result.red_flags == []
    assert result.ai_error is None


def test_score_lead_with_red_flags():
    response = json.dumps({
        "lead_score": 15,
        "priority_tier": "Cold",
        "intent_summary": "Student looking for free information for a school project.",
        "suggested_opener": "Hi there, thank you for reaching out.",
        "red_flags": ["student inquiry", "no budget signal"],
    })
    client = mock_client_with_response(response)
    lead   = make_normalized_lead(message="I am a student and need info for a school project please send for free")
    result = score_lead(lead, client)

    assert result.ai_success is True
    assert result.priority_tier == PriorityTier.COLD
    assert "student inquiry" in result.red_flags


# ── Fallback cases ────────────────────────────────────────────────────────────

def test_fallback_on_empty_response():
    client = mock_client_with_response("")
    result = score_lead(make_normalized_lead(), client)

    assert result.ai_success is False
    assert result.lead_score == 0
    assert "ai_error" in result.red_flags
    assert result.ai_error is not None


def test_fallback_on_invalid_json():
    client = mock_client_with_response("Sorry, I cannot help with that.")
    result = score_lead(make_normalized_lead(), client)

    assert result.ai_success is False
    assert "ai_error" in result.red_flags


def test_fallback_on_missing_keys():
    # Valid JSON but missing required keys
    bad_response = json.dumps({"lead_score": 50, "priority_tier": "Warm"})
    client = mock_client_with_response(bad_response)
    result = score_lead(make_normalized_lead(), client)

    assert result.ai_success is False


def test_fallback_on_invalid_priority_tier():
    bad_response = json.dumps({
        "lead_score": 50,
        "priority_tier": "Medium",   # invalid — not Hot/Warm/Cold
        "intent_summary": "Test",
        "suggested_opener": "Hi",
        "red_flags": [],
    })
    client = mock_client_with_response(bad_response)
    result = score_lead(make_normalized_lead(), client)

    assert result.ai_success is False


def test_fallback_on_rate_limit():
    client = MagicMock()
    client.messages.create.side_effect = RateLimitError(
        message="rate limited", response=MagicMock(status_code=429), body={}
    )
    result = score_lead(make_normalized_lead(), client)

    assert result.ai_success is False
    assert "Rate limit" in result.ai_error


def test_fallback_on_timeout():
    client = MagicMock()
    client.messages.create.side_effect = APITimeoutError(request=MagicMock())
    result = score_lead(make_normalized_lead(), client)

    assert result.ai_success is False
    assert "timeout" in result.ai_error.lower()


def test_fallback_on_empty_message():
    """Defensive: score_lead should short-circuit if message is empty."""
    client = MagicMock()
    lead   = make_normalized_lead(message="")
    result = score_lead(lead, client)

    assert result.ai_success is False
    client.messages.create.assert_not_called()  # No API call made


def test_fallback_response_contains_name():
    """Fallback opener should be personalized with the lead's name."""
    client = mock_client_with_response("")
    lead   = make_normalized_lead(full_name="Taylor Smith")
    result = score_lead(lead, client)

    assert "Taylor Smith" in result.suggested_opener


# ── _parse_and_validate unit tests ────────────────────────────────────────────

def test_parse_strips_markdown_fencing():
    fenced = f"```json\n{VALID_AI_RESPONSE}\n```"
    parsed = _parse_and_validate(fenced)
    assert parsed["lead_score"] == 82


def test_parse_raises_on_empty_string():
    with pytest.raises(ValueError, match="Empty"):
        _parse_and_validate("")


def test_parse_raises_on_missing_key():
    bad = json.dumps({"lead_score": 50})
    with pytest.raises(ValueError, match="Missing keys"):
        _parse_and_validate(bad)