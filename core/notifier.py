import logging
import requests
from models.lead import EnrichedLead, NormalizedLead, LeadRoute

logger = logging.getLogger(__name__)

TIER_EMOJI = {"Hot": "🔥", "Warm": "🌤️", "Cold": "🧊"}


def _post_to_slack(webhook_url: str, text: str) -> None:
    """Send a plain-text message to a Slack incoming webhook URL."""
    if not webhook_url:
        logger.warning("Slack webhook URL not configured — skipping notification")
        return
    try:
        resp = requests.post(webhook_url, json={"text": text}, timeout=5)
        resp.raise_for_status()
    except requests.RequestException as e:
        # Non-fatal — log and continue; the lead is already saved to Sheets
        logger.error("Slack notification failed: %s", e)


def notify_qualified_lead(lead: EnrichedLead, hot_webhook: str, pipeline_webhook: str) -> None:
    """
    Send a rich Slack notification for a fully scored lead.
    Hot leads → #sales-hot-leads with @channel mention.
    Warm/Cold  → #sales-pipeline without mention.
    """
    ai    = lead.ai
    emoji = TIER_EMOJI.get(ai.priority_tier.value, "📋")
    tier  = ai.priority_tier.value
    mention = "<!channel> " if tier == "Hot" else ""

    red_flag_line = (
        f"*Red Flags:* {' · '.join(ai.red_flags)}"
        if ai.red_flags
        else " *Red Flags:* None"
    )

    ai_error_line = (
        f"\n *Note:* AI scoring failed ({ai.ai_error}) — manual review required."
        if not ai.ai_success
        else ""
    )

    text = (
        f"{mention}{emoji} *{tier.upper()} LEAD* — {lead.full_name} @ {lead.company_name}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f" *Score:* {ai.lead_score}/100  |  *Tier:* {tier}\n"
        f" *Title:* {lead.job_title}  |  *Size:* {lead.company_size}\n"
        f" *Budget:* {lead.budget_range or 'not provided'}\n\n"
        f" *Intent:* {ai.intent_summary}\n\n"
        f" *Suggested Opener:*\n_{ai.suggested_opener}_\n\n"
        f"{red_flag_line}{ai_error_line}\n\n"
        f" Reply to: {lead.email}"
    )

    webhook_url = hot_webhook if tier == "Hot" else pipeline_webhook
    _post_to_slack(webhook_url, text)


def notify_low_context_lead(lead: NormalizedLead, pipeline_webhook: str) -> None:
    """Lightweight alert for leads whose message was too short for AI scoring."""
    text = (
        f" *Low-Context Lead* — Needs Manual Follow-Up\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"*Name:* {lead.full_name} @ {lead.company_name or '(no company)'}\n"
        f"*Email:* {lead.email}\n"
        f"*Message:* _{lead.message}_\n\n"
        f"Message was too short for AI scoring. Please follow up manually."
    )
    _post_to_slack(pipeline_webhook, text)


def notify_incomplete_lead(lead: NormalizedLead, pipeline_webhook: str) -> None:
    """Alert for leads that failed validation — no AI call was made."""
    text = (
        f" *Incomplete Lead Submission* — Not Processed\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"*Missing / Invalid Fields:* {', '.join(lead.missing_fields)}\n"
        f"*Name:* {lead.full_name or '(blank)'}\n"
        f"*Email:* {lead.email or '(blank)'}\n"
        f"*Message preview:* {lead.message[:80] or '(blank)'}\n\n"
        f"This submission was logged but not scored."
    )
    _post_to_slack(pipeline_webhook, text)