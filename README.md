# Intelligent Document Billing System (MVP)

For automatically extracting data from invoices and related documents.

Hybrid agent orchestrator + deterministic tools scaffold for extracting user-requested fields and appending results to spreadsheets.

## Quickstart

Install dependencies:

```
pip install -r requirements.txt
```

Web API (FastAPI):

```
pip install fastapi uvicorn python-multipart
uvicorn src.api:app --reload
```

Then open `http://127.0.0.1:8000/` to use the minimal UI.
In the UI, choose `Run type = Batch` and select multiple files for a multi-file run.
For Google Sheets runs, paste a sheet URL/ID into `Google Sheet link`; tabs auto-load into the `Sheet/Tab` dropdown.
Google Sheets output format defaults to `wide` (one row per document). Use `long` for debug-style one row per field.
Optional `Column mapping (JSON)` lets you pin field columns, e.g. `{"date":"A","time":"B"}`.

Profile editor endpoints (dev-only, local-only):
- `GET /profiles` lists available profile YAMLs.
- `GET /profiles/{name}` returns aliases/patterns only.
- `POST /profiles/{name}/mappings` appends aliases/patterns for a field.
- `POST /run/batch` accepts `files` (multipart list) and processes uploads sequentially.
- `POST /jobs` creates a background batch job.
- `GET /jobs/{job_id}` returns job status and partial/final results.
- `GET /jobs` lists recent jobs.
- `GET /runs` shows the recent runs page in the browser.
- `GET /google_sheets/tabs?spreadsheet=<url_or_id>` resolves spreadsheet ID and lists tab names.

Job persistence:
- SQLite DB is stored at `artifacts/jobs/jobs.db`.
- Per-file full results are stored at `artifacts/jobs/<job_id>/*.json`.

Create a `.env` (example):

```
LLM_PROVIDER=regex
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=

GSHEETS_SPREADSHEET_ID=
GOOGLE_APPLICATION_CREDENTIALS=

EXCEL_FILE_ID=
MS_TENANT_ID=
MS_CLIENT_ID=
MS_CLIENT_SECRET=
```

Run the CLI (dry-run):

```
python -m src.main run --input ./testvelox.pdf --fields date,time --dest google_sheets --sheet "Thursday" --dry-run
```

## Google Sheets Setup + Real Run (non-dry-run)

Required environment variables (names only):
- `GSHEETS_SPREADSHEET_ID`
- `GOOGLE_APPLICATION_CREDENTIALS`

Share the sheet with the service account:
1) Open the service account JSON at `GOOGLE_APPLICATION_CREDENTIALS`.
2) Copy the `client_email` value.
3) In Google Sheets, click **Share** and add that email with **Editor** access.
If tab loading fails in the UI, share the sheet with that service account email.

Verify tab creation:
- If the tab name you pass via `--sheet` doesn’t exist (e.g., `Thursday`), the app will create it.
- You can confirm by refreshing the spreadsheet after the run.

Commands to run:

Dry-run (no API calls):
```
python -m src.main run --input ./testvelox.pdf --fields date,time --dest google_sheets --sheet "Thursday" --dry-run
```

Real run (appends rows):
```
export GSHEETS_SPREADSHEET_ID="your_spreadsheet_id"
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service_account.json"
python -m src.main run --input ./testvelox.pdf --fields date,time --dest google_sheets --sheet "Thursday"
```

Note: For service accounts, share the target spreadsheet with the service account email.

If you see import errors for `google.oauth2` or `googleapiclient`, ensure you installed:
```
pip install google-api-python-client google-auth google-auth-httplib2
```

Manual smoke test (not for CI):

```
python -c "from src.uploader.google_sheets import smoke_test_google_sheets; smoke_test_google_sheets()"
```

## Smoke Test (Google Sheets)

One-command real append (manual only; do not run in CI):

```
export GSHEETS_SPREADSHEET_ID="your_spreadsheet_id"
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service_account.json"
python -m src.main run --input ./testvelox.pdf --fields date,time --dest google_sheets --sheet "Thursday" --profile ups --smoke
```

## Reliability + Trace

- Retries: OpenAI + Google Sheets calls retry with exponential backoff (3 attempts).
- Timeouts: network calls use a 30s timeout.
- Run ID: set `RUN_ID` env var to tag logs and output.
- Trace export: set `TRACE_FILE=/path/to/trace.json` to write a trace summary (no raw text unless `--debug-artifacts`).

## CLI

Required:
- `--input` path to PDF/JPG/PNG
- `--fields` comma-separated list of requested fields
- `--dest` `google_sheets` | `onedrive_excel`
- `--sheet` target sheet/tab name

Optional:
- `--profile` profile hint pack (`ups`, `medical_lab`, ...)
- `--mode` `kv` (default) or `wide`
- `--output-format` `wide` (default) or `long` for Google Sheets writes
- `--column-map` optional JSON field->column map, e.g. `{"date":"A","time":"B"}`
- `--include-metadata` include metadata columns when `--output-format wide`
- `--dry-run` (no uploads)
- `--debug-artifacts` (save raw text/OCR in the future)
- `--min-confidence` confidence threshold for review flags

## Profiles

Profiles live in `profiles/` and provide optional hint packs. They never override the user-requested fields.

## Environment (future wiring)

Google Sheets:
- `GSHEETS_SPREADSHEET_ID`
- `GOOGLE_APPLICATION_CREDENTIALS`

OneDrive Excel:
- `MS_TENANT_ID`
- `MS_CLIENT_ID`
- `MS_CLIENT_SECRET`
- `EXCEL_FILE_ID`

LLM:
- `LLM_PROVIDER`
- `OPENAI_API_KEY`
