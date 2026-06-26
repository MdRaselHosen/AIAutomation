
import re
from datetime import datetime, timezone
from models.lead import LeadInput, NormalizedLead, LeadRoute

Low_context_thres = 25

Email_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

SPAM_SIGNALS = ["mailinator.com", "guerrillamail", "tempmail"]

def _is_spam(email: str, job_title: str, message: str) -> bool:
    domain = email.split("@")[-1] if "@" in email else ""
    if any(s in domain for s in SPAM_SIGNALS):
        return True
    if job_title.lower() == "student":
        return True
    return False

def normalize_and_validate(raw: LeadInput) -> NormalizedLead:
    """
    Stage 2: Normalize all string fields, validate required fields,
    detect email format errors, and assign a routing decision.

    Route priority (highest -> lowest):
        INCOMPLETE - required field missing or email malformed
        LOW_CONTEXT - message present but under threshold
        QUALIFIED - passes all checks, ready for AI scoring
    """

    full_name    = (raw.full_name    or "").strip()
    email        = (raw.email        or "").strip().lower()
    message      = (raw.message      or "").strip()
    company_name = (raw.company_name or "").strip()
    job_title    = (raw.job_title    or "").strip()
    phone        = (raw.phone        or "").strip()
    company_size = (raw.company_size or "").strip()
    budget_range = (raw.budget_range or "").strip()

    missing: list[str] = []
    if not full_name:
        missing.append("full_name")
    if not email:
        missing.append("email")
    elif not Email_RE.match(email):
        missing.append("email_format_invalid")
    if not message:
        missing.append("message")

    if missing:
        route = LeadRoute.INCOMPLETE
    elif _is_spam(email, job_title, message):
        route = LeadRoute.LOW_CONTEXT   # or add a SPAM route if you want
    elif len(message) < Low_context_thres:
        route = LeadRoute.LOW_CONTEXT
    else:
        route = LeadRoute.QUALIFIED

    return NormalizedLead(
        full_name=full_name,
        email=email,
        company_name=company_name,
        job_title=job_title,
        phone=phone,
        company_size=company_size,
        budget_range=budget_range,
        message=message,
        route=route,
        missing_fields=missing,
        message_length=len(message),
        received_at=datetime.now(timezone.utc).isoformat(),
    )




