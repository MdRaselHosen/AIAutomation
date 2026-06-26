import pytest
from models.lead import LeadInput, LeadRoute
from core.validator import normalize_and_validate

def make_lead(**kwargs) -> LeadInput:
    defaults = {
        "full_name": "Jordan Ellis",
        "email": "jordan@example.com",
        "company_name": "Example Corp",
        "job_title": "Operations Manager",
        "phone": "",
        "company_size": "11-50",
        "budget_range": "$5k/mo",
        "message": "We need to automate our onboarding process before headcount doubles.",
    }
    defaults.update(kwargs)
    return LeadInput(**defaults)

def test_qualified_lead_routes_correctly():
    lead = normalize_and_validate(make_lead())
    assert lead.route == LeadRoute.QUALIFIED
    assert lead.missing_fields == []

def test_missing_message_routes_incomplete():
    lead = normalize_and_validate(make_lead(message=""))
    assert lead.route == LeadRoute.INCOMPLETE
    assert "message" in lead.missing_fields

def test_missing_name_routes_incomplete():
    lead = normalize_and_validate(make_lead(full_name=""))
    assert lead.route == LeadRoute.INCOMPLETE
    assert "full_name" in lead.missing_fields

def test_missing_email_routes_incomplete():
    lead = normalize_and_validate(make_lead(email=""))
    assert lead.route == LeadRoute.INCOMPLETE
    assert "email" in lead.missing_fields


 
def test_invalid_email_format_routes_incomplete():
    lead = normalize_and_validate(make_lead(email="not-an-email"))
    assert lead.route == LeadRoute.INCOMPLETE
    assert "email_format_invalid" in lead.missing_fields


 
def test_short_message_routes_low_context():
    lead = normalize_and_validate(make_lead(message="hi there"))  # 8 chars < 10
    assert lead.route == LeadRoute.LOW_CONTEXT
 
 
def test_message_exactly_at_threshold_routes_low_context():
    lead = normalize_and_validate(make_lead(message="123456789"))  # 9 chars < 10
    assert lead.route == LeadRoute.LOW_CONTEXT
 
 
def test_message_at_threshold_routes_qualified():
    lead = normalize_and_validate(make_lead(message="1234567890"))  # exactly 10 chars
    assert lead.route == LeadRoute.QUALIFIED
 
 
# ── Normalization tests ───────────────────────────────────────────────────────
 
def test_email_is_lowercased():
    lead = normalize_and_validate(make_lead(email="  Jordan@EXAMPLE.COM  "))
    assert lead.email == "jordan@example.com"
 
 
def test_whitespace_is_trimmed():
    lead = normalize_and_validate(make_lead(full_name="  Jordan Ellis  ", message="  Need automation help  "))
    assert lead.full_name == "Jordan Ellis"
    assert lead.message == "Need automation help"
 
 
def test_none_fields_treated_as_empty():
    lead = normalize_and_validate(make_lead(company_name=None, job_title=None))
    assert lead.company_name == ""
    assert lead.job_title == ""
 
 
def test_received_at_is_set():
    lead = normalize_and_validate(make_lead())
    assert lead.received_at  # non-empty ISO timestamp
    assert "T" in lead.received_at   # basic ISO 8601 check
 
 
def test_message_length_is_calculated():
    msg = "We need help automating our workflow"
    lead = normalize_and_validate(make_lead(message=msg))
    assert lead.message_length == len(msg)
 