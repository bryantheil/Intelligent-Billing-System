#!/usr/bin/env bash
set -euo pipefail

required_vars=(
  "GSHEETS_SPREADSHEET_ID"
  "GOOGLE_APPLICATION_CREDENTIALS"
)

missing=0
for var in "${required_vars[@]}"; do
  if [[ -z "${!var:-}" ]]; then
    echo "Missing required env var: ${var}" >&2
    missing=1
  fi
done

if [[ "${missing}" -ne 0 ]]; then
  echo "Set the missing env vars and re-run." >&2
  exit 1
fi

python -m src.main run \
  --input tests/fixtures/sample_scan.pdf \
  --fields date,time,inventory_account,service_order_number \
  --dest google_sheets \
  --sheet "Thursday"
