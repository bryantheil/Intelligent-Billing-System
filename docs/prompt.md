## Agent + Tools Cursor Prompt

You are my senior engineer. Build an MVP for an **Intelligent Document Billing System** using a **Hybrid Agent Architecture**: an **AI agent orchestrator** that plans and routes work, and a set of **deterministic tools** that do extraction, validation, and spreadsheet writes. The system must ingest **PDF, JPG, JPEG, PNG**, extract **any user-requested fields** at runtime, and upload results to a user-specified **sheet/tab** in either **Google Sheets** or **Excel on OneDrive**.

---

# 0) High-Level Principle (Non-Negotiable)

* The **user’s requested fields** are the *only source of truth* for what to extract.
* “Domain profiles” (e.g., UPS vs Medical) are **optional hint packs**:

  * aliases/synonyms
  * validation heuristics
  * formatting/normalization rules
  * PII logging policies
  * extraction hints
* Profiles must **never hardcode required fields** unless the user omits `--fields` (optional convenience default).

---

# 1) MVP Outcome

Implement an end-to-end run that:

1. Ingests a document (demo: `./testvelox.pdf` or `/mnt/data/testvelox.pdf`)
2. Extracts text using text-first + OCR fallback (PDF) or OCR (images)
3. Extracts runtime-requested fields (demo fields: `date,time,inventory_account,service_order_number`)
4. Appends extracted results to a spreadsheet destination chosen at runtime:

   * Google Sheets OR OneDrive Excel
   * **and to the exact sheet/tab specified by the user**
5. Logs everything and outputs a final JSON result.

---

# 2) CLI (User-Driven)

Create a CLI:

### Required

* `--input` (path to PDF/JPG/PNG)
* `--fields` (comma-separated list of fields the user wants)
* `--dest` (`google_sheets` | `onedrive_excel`)
* `--sheet` (target sheet/tab name to write to)

### Optional

* `--profile` (optional hint pack: `ups`, `medical_lab`, etc.)
* `--mode` (`kv` default, optional `wide`)
* `--dry-run` (no writes, just prints output)
* `--debug-artifacts` (save extracted text/OCR outputs)
* `--min-confidence` (default threshold for needs_review)

Examples:

* `python -m src.main run --input ./testvelox.pdf --fields date,time,inventory_account,service_order_number --dest google_sheets --sheet "Thursday" --profile ups`
* `python -m src.main run --input ./invoice.png --fields invoice_number,total,vendor_name --dest onedrive_excel --sheet "ExtractedFields" --mode kv`

---

# 3) Architecture: Agent Orchestrator + Tools

## 3.1 Agent Orchestrator (Planner)

Implement an orchestrator module (the “agent”) that:

* Interprets CLI inputs + optional profile hints
* Chooses tool sequence:

  * file type detection
  * PDF text-first extraction vs OCR
  * dynamic field extraction (LLM)
  * validations + normalization
  * uploader destination
* Enforces guardrails:

  * only allowed spreadsheet operations: **append rows**
  * no deletion, no overwrites
  * respect `--dry-run`

The orchestrator must produce a traceable “plan” object (list of steps + reasoning string) for logs.

## 3.2 Tools (Deterministic)

Implement these tools as pure functions / classes with strict Pydantic input/output:

### Ingestion tools

1. `detect_file_type(path) -> FileType`
2. `extract_text_pdf_textfirst(path) -> ExtractedText`
3. `extract_text_ocr_pdf(path) -> ExtractedText`
4. `extract_text_ocr_image(path) -> ExtractedText`

### Extraction tool (LLM)

5. `extract_fields_llm(extracted_text: str, requested_fields: List[str], profile_hints: dict) -> FieldExtractionResult`

* Must return for each field:

  * `field_name`
  * `value` (string)
  * `confidence` float 0..1
  * `evidence` string snippet from the document
* Also return:

  * `overall_confidence`
  * `notes`
* Keep it generic: works for any field list.

### Validation & normalization tools

6. `normalize_fields(fields_result, profile_hints) -> NormalizedResult`
7. `validate_fields(normalized_result, min_confidence, profile_hints) -> ValidationResult`

* Sets `needs_review=true` if any field missing/low-confidence/validation-failed.
* Adds `notes` explaining why.

### Upload tools (append-only)

8. `append_rows_google_sheets(spreadsheet_id, sheet_name, rows) -> UploadResult`
9. `append_rows_onedrive_excel(file_id, sheet_name, rows) -> UploadResult`
10. `ensure_sheet_exists_*` (optional): if cannot create, fail with clear message.

---

# 4) Output Schema (Dynamic Fields Friendly)

## 4.1 Default Output Mode: `kv` (recommended MVP)

Append one row **per extracted field** to the user-chosen sheet/tab.

Columns to append (fixed schema):

* `document_id`
* `source_file`
* `file_type`
* `field_name`
* `field_value`
* `confidence`
* `evidence`
* `overall_confidence`
* `needs_review`
* `notes`
* `created_at`

This avoids dynamic columns and supports unlimited fields.

## 4.2 Optional Output Mode: `wide`

Append one row per document, auto-creating columns if missing:

* fixed metadata columns + one column per field_name.
  Leave as optional / stretch goal, but keep design extensible.

---

# 5) Domain Profiles (Optional Hint Packs)

Create `profiles/` directory with YAML profiles.

Profiles are **never mandatory** and must **not force fields**.

Example structure:

* `profiles/ups.yaml`
* `profiles/medical_lab.yaml`

Each profile may include:

* `aliases`: map canonical field → list of synonyms/labels
* `patterns`: optional regex hints for common fields
* `normalization`: field formatting rules (date/time/currency)
* `validation`: simple rules (e.g., numeric, date parse)
* `pii_policy`: logging/masking settings
* `default_fields`: optional convenience list used only if user omits `--fields`

At runtime:

* requested fields come from `--fields` always.
* profile hints only improve extraction and validation.

---

# 6) Guardrails & Reliability Requirements

* Default to append-only writes.
* Implement `--dry-run` that prints what would be uploaded.
* Log:

  * document_id
  * extraction route chosen
  * requested fields
  * per-field confidence
  * needs_review + notes
* Do not log full raw extracted text by default; in debug mode store locally.
* If sheet/tab does not exist:

  * try create if possible, otherwise return actionable error.

---

# 7) Deliverables (Repo + Code Quality)

## 7.1 Project Structure

* `src/`

  * `main.py` (CLI)
  * `pipeline.py` (orchestrator agent)
  * `config.py` (.env)
  * `logging_setup.py`
  * `schemas.py` (Pydantic)
  * `profiles.py` (load YAML)
  * `tools/`

    * `ingest.py` (detect file type)
    * `pdf_text.py`
    * `ocr.py`
    * `llm_extract.py`
    * `normalize_validate.py`
  * `uploader/`

    * `base.py`
    * `google_sheets.py`
    * `onedrive_excel.py`
* `profiles/`

  * `ups.yaml`
  * `medical_lab.yaml` (skeleton)
* `requirements.txt`
* `README.md`

## 7.2 .env Configuration

Google Sheets:

* `GSHEETS_SPREADSHEET_ID`
* `GOOGLE_APPLICATION_CREDENTIALS` (path to service account json)

OneDrive Excel:

* `MS_TENANT_ID`
* `MS_CLIENT_ID`
* `MS_CLIENT_SECRET`
* `EXCEL_FILE_ID`

Also include:

* `LLM_PROVIDER` / `OPENAI_API_KEY` (or chosen provider)

---

# 8) Acceptance Criteria

1. Accepts PDF/JPG/PNG inputs.
2. Extracts any runtime-requested fields.
3. Uploads to the **exact user-specified sheet/tab**.
4. Appends rows using the fixed `kv` schema.
5. If uncertain/missing, still uploads with `needs_review=true` and notes.
6. Modular tools + orchestrator; easy to add new profiles and destinations later.

---

# 9) Build Steps (What you should implement first)

Phase 1: ingestion + text extraction (PDF text-first + OCR fallback; image OCR)
Phase 2: LLM field extraction with dynamic fields + evidence/confidence
Phase 3: validation + kv row building
Phase 4: Google Sheets append with `--sheet`
Phase 5: OneDrive Excel append with `--sheet`
Phase 6: logging, dry-run, minimal tests

---
