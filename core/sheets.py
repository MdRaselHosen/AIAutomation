import logging
import gspread
from gspread.exceptions import WorksheetNotFound
from google.oauth2.service_account import Credentials
from models.lead import EnrichedLead, NormalizedLead

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def get_client(service_account_path: str) -> gspread.Client:
    """Build and return an authenticated gspread client."""
    creds = Credentials.from_service_account_file(service_account_path, scopes=SCOPES)
    return gspread.authorize(creds)


def _ensure_worksheet(sh: gspread.Spreadsheet, sheet_name: str, header_row: list[str]) -> gspread.Worksheet:
    try:
        return sh.worksheet(sheet_name)
    except WorksheetNotFound:
        logger.warning("Worksheet %s not found, creating it now.", sheet_name)
        ws = sh.add_worksheet(title=sheet_name, rows=1000, cols=max(10, len(header_row)))
        ws.append_row(header_row, value_input_option="RAW")
        return ws


def append_qualified_lead(
    lead: EnrichedLead,
    gc: gspread.Client,
    spreadsheet_id: str,
    sheet_name: str = "Qualified Leads",
) -> None:
    """
    Append one row to the Qualified Leads sheet.
    If the worksheet does not exist yet, create it with headers.
    """
    try:
        sh = gc.open_by_key(spreadsheet_id)
        ws = _ensure_worksheet(
            sh,
            sheet_name,
            [
                "received_at",
                "full_name",
                "email",
                "company_name",
                "job_title",
                "company_size",
                "budget_range",
                "message",
                "lead_score",
                "priority_tier",
                "intent_summary",
                "suggested_opener",
                "red_flags",
                "ai_success",
                "ai_error",
            ],
        )
        ai = lead.ai

        row = [
            lead.received_at,
            lead.full_name,
            lead.email,
            lead.company_name,
            lead.job_title,
            lead.company_size,
            lead.budget_range,
            lead.message,
            ai.lead_score,
            ai.priority_tier.value,
            ai.intent_summary,
            ai.suggested_opener,
            ", ".join(ai.red_flags),
            str(ai.ai_success),
            ai.ai_error or "",
        ]
        ws.append_row(row, value_input_option="USER_ENTERED")
        logger.info("Appended qualified lead for %s to Sheets", lead.email)

    except Exception as e:
        logger.error("Failed to append qualified lead to Sheets: %s", e)


def append_incomplete_lead(
    lead: NormalizedLead,
    gc: gspread.Client,
    spreadsheet_id: str,
    sheet_name: str = "Incomplete Leads",
) -> None:
    """Log an incomplete/invalid submission to a separate sheet tab."""
    try:
        sh = gc.open_by_key(spreadsheet_id)
        ws = _ensure_worksheet(
            sh,
            sheet_name,
            [
                "received_at",
                "full_name",
                "email",
                "missing_fields",
                "message_preview",
            ],
        )

        row = [
            lead.received_at,
            lead.full_name or "(blank)",
            lead.email or "(blank)",
            ", ".join(lead.missing_fields),
            lead.message[:200] if lead.message else "(blank)",
        ]
        ws.append_row(row, value_input_option="USER_ENTERED")
        logger.info("Logged incomplete lead to Sheets")

    except Exception as e:
        logger.error("Failed to log incomplete lead to Sheets: %s", e)