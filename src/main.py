from pathlib import Path
from dotenv import load_dotenv

import argparse
import json
import logging
import re
import tempfile
from typing import Dict, List

from .logging_setup import configure_logging
from .pipeline import run_pipeline
from .pdf_splitter import PdfPreprocessOptions, preprocess_document
from .schemas import PipelineRequest, model_to_dict
from .uploader.base import rows_to_payload

ROOT = Path(__file__).resolve().parents[1]  # project root (folder that contains src/)
load_dotenv(ROOT / ".env")

def _parse_fields(raw: str) -> List[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


_COL_RE = re.compile(r"^[A-Za-z]+$")


def _parse_column_map(raw: str) -> Dict[str, str]:
    text = (raw or "").strip()
    if not text:
        return {}
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("column map must be a JSON object")
    parsed: Dict[str, str] = {}
    for field_name, column in payload.items():
        if not isinstance(field_name, str) or not field_name.strip():
            raise ValueError("column map keys must be non-empty field names")
        if not isinstance(column, str) or not _COL_RE.fullmatch(column.strip()):
            raise ValueError(
                f"column map value for '{field_name}' must be column letters like A or AA"
            )
        parsed[field_name.strip()] = column.strip().upper()
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Intelligent Document Billing System")
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Run extraction pipeline")
    run_parser.add_argument("--input", required=True, help="Path to PDF/JPG/PNG")
    run_parser.add_argument("--fields", required=True, help="Comma-separated field list")
    run_parser.add_argument(
        "--dest",
        required=True,
        choices=["google_sheets", "onedrive_excel"],
        help="Upload destination",
    )
    run_parser.add_argument("--sheet", required=True, help="Target sheet/tab name")
    run_parser.add_argument("--profile", default=None, help="Profile hint pack")
    run_parser.add_argument("--mode", default="kv", choices=["kv", "wide"])
    run_parser.add_argument(
        "--output-format",
        default="wide",
        choices=["wide", "long"],
        help="Google Sheets destination format",
    )
    run_parser.add_argument(
        "--column-map",
        default="",
        help='Optional JSON mapping, e.g. {"date":"A","time":"B"}',
    )
    run_parser.add_argument("--include-metadata", action="store_true")
    run_parser.add_argument("--split-pdf-pages", action="store_true")
    run_parser.add_argument("--auto-rotate-pages", action="store_true")
    run_parser.add_argument("--dry-run", action="store_true")
    run_parser.add_argument("--debug-artifacts", action="store_true")
    run_parser.add_argument("--min-confidence", type=float, default=0.6)

    return parser


def main(argv: List[str] | None = None) -> int:
    configure_logging()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command != "run":
        parser.print_help()
        return 1

    try:
        column_map = _parse_column_map(args.column_map)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    logging.getLogger(__name__).info("pipeline_start", extra={"dest": args.dest})

    with tempfile.TemporaryDirectory(prefix="ibs-preprocess-") as tmp_dir:
        preprocess_result = preprocess_document(
            input_path=args.input,
            output_dir=tmp_dir,
            display_name=Path(args.input).name,
            options=PdfPreprocessOptions(
                split_pdf_pages=args.split_pdf_pages,
                auto_rotate_pages=args.auto_rotate_pages,
            ),
        )

        results = []
        for processed in preprocess_result.processed_files:
            request = PipelineRequest(
                input_path=processed.processed_file,
                fields=_parse_fields(args.fields),
                dest=args.dest,
                sheet=args.sheet,
                profile=args.profile,
                mode=args.mode,
                output_format=args.output_format,
                column_map=column_map,
                include_metadata=args.include_metadata,
                source_file_override=Path(args.input).name,
                page_number=processed.page_number,
                dry_run=args.dry_run,
                debug_artifacts=args.debug_artifacts,
                min_confidence=args.min_confidence,
            )
            result = run_pipeline(request)
            payload = rows_to_payload(result.rows) if args.dry_run else model_to_dict(result)
            if not args.dry_run:
                payload["source_file"] = processed.display_name
            results.append(payload)

    if len(results) == 1:
        print(json.dumps(results[0], indent=2))
        return 0

    print(
        json.dumps(
            {
                "original_file": preprocess_result.original_file,
                "was_split": preprocess_result.was_split,
                "pages_created": preprocess_result.pages_created,
                "rotation_applied": preprocess_result.rotation_applied,
                "results": results,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
