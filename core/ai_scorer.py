import json
import logging
from anthropic import Anthropic, APIError, APITimeoutError, RateLimitError

from models.lead import NormalizedLead, AIResult, PriorityTier

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a B2B lead qualification specialist with deep experience in SaaS and automation sales.
Analyze the inbound sales inquiry below and return ONLY a valid JSON object — no prose, no markdown fencing, no explanation.
Your output must be parseable by json.loads() with zero modification.
 
Return exactly this schema:
{
  "lead_score": <integer 1-100, reflecting overall fit, urgency, and buying intent>,
  "priority_tier": <"Hot" | "Warm" | "Cold">,
  "intent_summary": <one sentence, max 25 words, describing what the lead actually wants>,
  "suggested_opener": <1-2 sentences, personalized, that a sales rep could paste directly into an email>,
  "red_flags": <array of short strings e.g. ["no budget signal", "student inquiry"] or [] if none>
}
 
Scoring calibration:
- Hot  (70-100): clear pain point, decision-maker title, specific budget, urgency or deadline mentioned
- Warm (40-69):  genuine business interest but missing budget specificity or timeline
- Cold (1-39):   vague curiosity, student project, competitor research, spam signals, or no business context"""


def _build_user_message(lead: NormalizedLead) -> str:
    """Only send the fields the model actually needs — not the full payload."""
    return (
        f"Name: {lead.full_name}\n"
        f"Company: {lead.company_name} ({lead.company_size} employees)\n"
        f"Title: {lead.job_title}\n"
        f"Budget Range: {lead.budget_range or 'not provided'}\n"
        f"Message: {lead.message}"
    )
 

def _fallback(error_msg: str, lead: NormalizedLead) -> AIResult:
    """Safe default returned whenever the AI step fails for any reason."""
    logger.warning("AI scoring fallback triggered: %s", error_msg)
    return AIResult(
        lead_score=0,
        priority_tier=PriorityTier.COLD,
        intent_summary="AI analysis unavailable — manual review required.",
        suggested_opener=(
            f"Hi {lead.full_name}, thank you for reaching out. "
            "We'd love to learn more about your needs — someone from our team will be in touch shortly."
        ),
        red_flags=["ai_error"],
        ai_success=False,
        ai_error=error_msg,
    )

def _parse_and_validate(raw_text: str) -> dict:
    """
    Parse the model's response into a dict and validate all required keys.
    Raises ValueError on any problem so the caller can trigger the fallback.
    """
    # Strip accidental markdown fencing (defensive — the prompt forbids it)
    cleaned = raw_text.strip()
    for fence in ("```json", "```"):
        cleaned = cleaned.replace(fence, "")
    cleaned = cleaned.strip()
 
    if not cleaned:
        raise ValueError("Empty response from model")
 
    parsed = json.loads(cleaned)  # raises json.JSONDecodeError on bad JSON
 
    # Schema validation
    required_keys = {"lead_score", "priority_tier", "intent_summary", "suggested_opener", "red_flags"}
    missing = required_keys - parsed.keys()
    if missing:
        raise ValueError(f"Missing keys in AI response: {missing}")
 
    if not isinstance(parsed["lead_score"], int):
        raise ValueError("lead_score must be an integer")
 
    if parsed["priority_tier"] not in ("Hot", "Warm", "Cold"):
        raise ValueError(f"Invalid priority_tier: {parsed['priority_tier']}")
 
    if not isinstance(parsed["red_flags"], list):
        raise ValueError("red_flags must be a list")
 
    return parsed


def score_lead(lead: NormalizedLead, client: Anthropic) -> AIResult:
    """
    Call Claude Haiku to score a qualified lead.
    Returns an AIResult — never raises; all errors produce the fallback.
    """
    if not lead.message:
        return _fallback("Empty message reached AI scorer", lead)

    try:
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            temperature=0.2,        # Low temp → consistent scoring
            system=SYSTEM_PROMPT,
            messages=[
                {"role": "user", "content": _build_user_message(lead)}
            ],
        )

        raw_text = response.content[0].text
        parsed   = _parse_and_validate(raw_text)

        return AIResult(
            lead_score=parsed["lead_score"],
            priority_tier=PriorityTier(parsed["priority_tier"]),
            intent_summary=parsed["intent_summary"],
            suggested_opener=parsed["suggested_opener"],
            red_flags=parsed["red_flags"],
            ai_success=True,
            ai_error=None,
        )

    except RateLimitError as e:
        return _fallback(f"Rate limit hit: {e}", lead)
    except APITimeoutError as e:
        return _fallback(f"API timeout: {e}", lead)
    except APIError as e:
        return _fallback(f"Anthropic API error: {e}", lead)
    except (json.JSONDecodeError, ValueError) as e:
        return _fallback(f"Response parse error: {e}", lead)
    except Exception as e:
        return _fallback(f"Unexpected error: {e}", lead)
