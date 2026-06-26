# Lead Qualification API

This project receives inbound lead submissions, validates and routes them, scores qualified leads with AI, writes qualified or incomplete leads to Google Sheets, and sends Slack notifications.

## Setup

1. Activate your virtual environment:
   ```bash
   source aiautoenv/bin/activate
   ```

2. Copy `.env.example` to `.env` and fill in your values:
   ```bash
   cp .env.example .env
   ```

3. Make sure the following variables are set in `.env`:
   - `ANTHROPIC_API_KEY`
   - `GOOGLE_SERVICE_ACCOUNT_PATH`
   - `GOOGLE_SPREADSHEET_ID`
   - `SLACK_HOT_WEBHOOK_URL`
   - `SLACK_PIPELINE_WEBHOOK_URL`

4. Share your Google Sheet with the service account email from your JSON credentials file, e.g.: `aiautomation@aiautomation-500517.iam.gserviceaccount.com`.

5. Run the app:
   ```bash
   uvicorn main:app --reload --port 8080
   ```

## Google Sheets requirements

The project expects these worksheet tabs:

- `Qualified Leads`
- `Incomplete Leads`

If a worksheet is missing, the application will create it automatically and add headers.

## Test the API

Use one of the sample payloads in `tests/payloads`:

```bash
curl -X POST http://localhost:8080/webhook/inbound-lead \
  -H "Content-Type: application/json" \
  -d @tests/payloads/complete_lead.json
```

## Debugging

- If you see `Cold` + `0` for qualified leads, the AI step is using a fallback because the model response failed.
- Check the startup logs for:
  - missing environment variables
  - Google Sheets access errors

## Notes

- Keep `.env` and your service account JSON private.
- `.gitignore` now excludes `.env` and local Python artifacts.
