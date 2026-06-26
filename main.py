import logging
import os

from anthropic import Anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
 
from core import (
    normalize_and_validate,
    score_lead,
    notify_qualified_lead,
    notify_low_context_lead,
    notify_incomplete_lead,
    get_client,
    append_qualified_lead,
    append_incomplete_lead,
)
from models.lead import (
    LeadInput,
    EnrichedLead,
    WebhookResponse,
    LeadRoute,
)
 
# ── Setup ─────────────────────────────────────────────────────────────────────
load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")
logger = logging.getLogger(__name__)
 
app = FastAPI(
    title="Lead Qualification API",
    description="AI-powered inbound lead triage — webhook receiver",
    version="1.0.0",
)
 
# ── Clients (initialised once at startup) ────────────────────────────────────
anthropic_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
sheets_client = get_client(os.getenv("GOOGLE_SERVICE_ACCOUNT_PATH", "service_account.json"))

SPREADSHEET_ID         = os.getenv("GOOGLE_SPREADSHEET_ID", "")
SLACK_HOT_WEBHOOK      = os.getenv("SLACK_HOT_WEBHOOK_URL", "")
SLACK_PIPELINE_WEBHOOK = os.getenv("SLACK_PIPELINE_WEBHOOK_URL", "")

@app.on_event("startup")
def startup_checks():
    missing = []
    if not os.getenv("ANTHROPIC_API_KEY"):
        missing.append("ANTHROPIC_API_KEY")
    if not os.getenv("GOOGLE_SERVICE_ACCOUNT_PATH"):
        missing.append("GOOGLE_SERVICE_ACCOUNT_PATH")
    if not SPREADSHEET_ID:
        missing.append("GOOGLE_SPREADSHEET_ID")

    for env_name in missing:
        logger.warning("Missing required environment variable: %s", env_name)

    if SPREADSHEET_ID and sheets_client:
        try:
            sh = sheets_client.open_by_key(SPREADSHEET_ID)
            logger.info("Google Sheet accessible: %s", sh.title)
        except Exception as e:
            logger.error("Google Sheets startup check failed: %s", e)

# ── Next-step messages returned synchronously to the caller (Option C) ────────
NEXT_STEP = {
    "Hot":  "Our team will reach out within 2 hours to discuss your needs.",
    "Warm": "A team member will be in touch within 1 business day.",
    "Cold": "Thank you for your interest. We will review your inquiry and follow up shortly.",
}
 
 
# ── Health check ─────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok"}
 
 
# ── Main webhook ──────────────────────────────────────────────────────────────
@app.post("/webhook/inbound-lead", response_model=WebhookResponse)
async def inbound_lead(raw: LeadInput):
    """
    Receive a lead submission and run the full 4-stage pipeline:
      1. Validate & normalize
      2. Route (INCOMPLETE / LOW_CONTEXT / QUALIFIED)
      3. AI scoring (QUALIFIED only)
      4. Write to Google Sheets + send Slack notification
      5. Return synchronous JSON response to caller (Option C bonus)
    """
    logger.info("Received lead submission from: %s", raw.email or "(no email)")
 
    # ── Stage 2: Validate & Normalize ────────────────────────────────────────
    lead = normalize_and_validate(raw)
    logger.info("Lead routed as: %s", lead.route)
 
    # ── Stage 2a: INCOMPLETE ──────────────────────────────────────────────────
    if lead.route == LeadRoute.INCOMPLETE:
        append_incomplete_lead(lead, sheets_client, SPREADSHEET_ID)
        notify_incomplete_lead(lead, SLACK_PIPELINE_WEBHOOK)
        return WebhookResponse(
            status="rejected",
            next_step=f"Submission incomplete. Missing or invalid: {', '.join(lead.missing_fields)}.",
        )
 
    # ── Stage 2b: LOW_CONTEXT ─────────────────────────────────────────────────
    if lead.route == LeadRoute.LOW_CONTEXT:
        notify_low_context_lead(lead, SLACK_PIPELINE_WEBHOOK)
        return WebhookResponse(
            status="received",
            next_step="Thanks for reaching out! Could you tell us a bit more about what you're looking for?",
        )
 
    # ── Stage 3: AI Scoring ───────────────────────────────────────────────────
    ai_result = score_lead(lead, anthropic_client)
 
    # ── Assemble enriched lead record ─────────────────────────────────────────
    enriched = EnrichedLead(
        full_name=lead.full_name,
        email=lead.email,
        company_name=lead.company_name,
        job_title=lead.job_title,
        phone=lead.phone,
        company_size=lead.company_size,
        budget_range=lead.budget_range,
        message=lead.message,
        received_at=lead.received_at,
        ai=ai_result,
    )
 
    # ── Stage 4: Dual output ──────────────────────────────────────────────────
    append_qualified_lead(enriched, sheets_client, SPREADSHEET_ID)
    notify_qualified_lead(enriched, SLACK_HOT_WEBHOOK, SLACK_PIPELINE_WEBHOOK)
 
    # ── Stage 5: Synchronous response (Option C) ──────────────────────────────
    tier = ai_result.priority_tier.value
    return WebhookResponse(
        status="qualified",
        priority_tier=tier,
        lead_score=ai_result.lead_score,
        next_step=NEXT_STEP.get(tier, NEXT_STEP["Cold"]),
        details=ai_result.ai_error if not ai_result.ai_success else None,
    )
 

