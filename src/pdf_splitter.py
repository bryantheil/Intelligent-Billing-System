from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Any

from .tools.ingest import detect_file_type

try:
    import fitz  # type: ignore
except Exception:  # pragma: no cover - import failure is environment-specific
    fitz = None  # type: ignore[assignment]


_ALLOWED_ROTATIONS = {0, 90, 180, 270}


@dataclass(frozen=True)
class PdfPreprocessOptions:
    """Controls PDF preprocessing behavior."""

    split_pdf_pages: bool = False
    auto_rotate_pages: bool = False
    rotation_confidence_threshold: float = 3.0
    render_scale: float = 2.0


@dataclass(frozen=True)
class ProcessedDocumentFile:
    """Represents one downstream-usable file produced by preprocessing."""

    original_file: str
    processed_file: str
    display_name: str
    page_number: int | None = None
    page_count: int | None = None
    file_type: str = "unknown"
    rotation_applied_degrees: int = 0
    rotation_detected_degrees: int | None = None
    rotation_source: str | None = None
    notes: tuple[str, ...] = ()

    @property
    def rotation_applied(self) -> bool:
        return self.rotation_applied_degrees % 360 != 0


@dataclass(frozen=True)
class DocumentPreprocessResult:
    """Structured preprocessing result for API, CLI, or pipeline callers."""

    original_file: str
    processed_files: tuple[ProcessedDocumentFile, ...]
    file_type: str
    was_split: bool
    pages_created: int
    rotation_applied: bool
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class _RotationDecision:
    correction_degrees: int = 0
    detected_degrees: int | None = None
    source: str | None = None
    notes: tuple[str, ...] = ()


def _require_fitz() -> Any:
    if fitz is None:
        raise RuntimeError("PDF preprocessing requires pymupdf")
    return fitz


def _safe_stem(name: str) -> str:
    stem = Path(name or "document").stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", stem)
    return cleaned or "document"


def count_pdf_pages(pdf_path: str) -> int:
    """Return the number of pages in a PDF."""

    fitz_mod = _require_fitz()
    document = fitz_mod.open(pdf_path)
    try:
        return int(document.page_count)
    finally:
        document.close()


def preprocess_document(
    input_path: str,
    output_dir: str,
    *,
    display_name: str | None = None,
    options: PdfPreprocessOptions | None = None,
) -> DocumentPreprocessResult:
    """Preprocess a document into downstream-ready files without mutating the source.

    Non-PDF inputs are returned unchanged as a single processed file entry.
    PDF inputs may be split into one-page PDFs and/or normalized into an upright
    orientation depending on the provided options.
    """

    preprocess_options = options or PdfPreprocessOptions()
    original_file = str(Path(input_path))
    source_name = Path(display_name or input_path).name or Path(input_path).name or "document"
    file_type = detect_file_type(original_file).file_type.value

    if file_type != "pdf":
        processed = ProcessedDocumentFile(
            original_file=original_file,
            processed_file=original_file,
            display_name=source_name,
            page_number=None,
            page_count=None,
            file_type=file_type,
        )
        return DocumentPreprocessResult(
            original_file=original_file,
            processed_files=(processed,),
            file_type=file_type,
            was_split=False,
            pages_created=1,
            rotation_applied=False,
        )

    fitz_mod = _require_fitz()
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    source_doc = fitz_mod.open(original_file)
    try:
        page_count = int(source_doc.page_count)
        if page_count <= 0:
            raise RuntimeError("PDF has no pages")

        if preprocess_options.split_pdf_pages:
            processed_files = _build_split_outputs(
                source_doc=source_doc,
                original_file=original_file,
                target_dir=target_dir,
                source_name=source_name,
                options=preprocess_options,
            )
            return DocumentPreprocessResult(
                original_file=original_file,
                processed_files=tuple(processed_files),
                file_type=file_type,
                was_split=True,
                pages_created=len(processed_files),
                rotation_applied=any(item.rotation_applied for item in processed_files),
            )

        if not preprocess_options.auto_rotate_pages:
            processed = ProcessedDocumentFile(
                original_file=original_file,
                processed_file=original_file,
                display_name=source_name,
                page_number=None,
                page_count=page_count,
                file_type=file_type,
            )
            return DocumentPreprocessResult(
                original_file=original_file,
                processed_files=(processed,),
                file_type=file_type,
                was_split=False,
                pages_created=1,
                rotation_applied=False,
            )

        rotation_decisions = [
            _determine_rotation_for_page(source_doc, page_index, preprocess_options)
            for page_index in range(page_count)
        ]
        if not any(decision.correction_degrees for decision in rotation_decisions):
            processed = ProcessedDocumentFile(
                original_file=original_file,
                processed_file=original_file,
                display_name=source_name,
                page_number=None,
                page_count=page_count,
                file_type=file_type,
                notes=tuple(note for decision in rotation_decisions for note in decision.notes),
            )
            return DocumentPreprocessResult(
                original_file=original_file,
                processed_files=(processed,),
                file_type=file_type,
                was_split=False,
                pages_created=1,
                rotation_applied=False,
                notes=tuple(note for decision in rotation_decisions for note in decision.notes),
            )

        output_path = target_dir / f"{_safe_stem(source_name)}__upright.pdf"
        output_doc = fitz_mod.open()
        try:
            file_notes: list[str] = []
            detected_rotation = None
            rotation_source = None
            for page_index, decision in enumerate(rotation_decisions):
                _copy_page_to_output(
                    output_doc=output_doc,
                    source_doc=source_doc,
                    page_index=page_index,
                    rotate_degrees=decision.correction_degrees,
                )
                file_notes.extend(decision.notes)
                if detected_rotation is None and decision.detected_degrees is not None:
                    detected_rotation = decision.detected_degrees
                if rotation_source is None and decision.source:
                    rotation_source = decision.source
            output_doc.save(str(output_path), garbage=4, deflate=True)
        finally:
            output_doc.close()

        processed = ProcessedDocumentFile(
            original_file=original_file,
            processed_file=str(output_path),
            display_name=source_name,
            page_number=None,
            page_count=page_count,
            file_type=file_type,
            rotation_applied_degrees=max(
                (decision.correction_degrees for decision in rotation_decisions),
                default=0,
            ),
            rotation_detected_degrees=detected_rotation,
            rotation_source=rotation_source,
            notes=tuple(file_notes),
        )
        return DocumentPreprocessResult(
            original_file=original_file,
            processed_files=(processed,),
            file_type=file_type,
            was_split=False,
            pages_created=1,
            rotation_applied=True,
            notes=tuple(file_notes),
        )
    finally:
        source_doc.close()


def _build_split_outputs(
    *,
    source_doc: Any,
    original_file: str,
    target_dir: Path,
    source_name: str,
    options: PdfPreprocessOptions,
) -> list[ProcessedDocumentFile]:
    processed_files: list[ProcessedDocumentFile] = []
    stem = _safe_stem(source_name)
    page_count = int(source_doc.page_count)

    for page_index in range(page_count):
        page_number = page_index + 1
        decision = _determine_rotation_for_page(source_doc, page_index, options)
        out_name = f"{stem}__page-{page_number:03d}.pdf"
        out_path = target_dir / out_name
        output_doc = _require_fitz().open()
        try:
            _copy_page_to_output(
                output_doc=output_doc,
                source_doc=source_doc,
                page_index=page_index,
                rotate_degrees=decision.correction_degrees,
            )
            output_doc.save(str(out_path), garbage=4, deflate=True)
        finally:
            output_doc.close()

        processed_files.append(
            ProcessedDocumentFile(
                original_file=original_file,
                processed_file=str(out_path),
                display_name=f"{source_name}#page-{page_number:03d}",
                page_number=page_number,
                page_count=page_count,
                file_type="pdf",
                rotation_applied_degrees=decision.correction_degrees,
                rotation_detected_degrees=decision.detected_degrees,
                rotation_source=decision.source,
                notes=decision.notes,
            )
        )

    return processed_files


def _copy_page_to_output(
    *,
    output_doc: Any,
    source_doc: Any,
    page_index: int,
    rotate_degrees: int,
) -> None:
    page = source_doc.load_page(page_index)
    source_rect = page.rect
    normalized_rotation = rotate_degrees % 360

    if normalized_rotation in {90, 270}:
        width = float(source_rect.height)
        height = float(source_rect.width)
    else:
        width = float(source_rect.width)
        height = float(source_rect.height)

    output_page = output_doc.new_page(width=width, height=height)
    output_page.show_pdf_page(output_page.rect, source_doc, page_index, rotate=normalized_rotation)


def _determine_rotation_for_page(source_doc: Any, page_index: int, options: PdfPreprocessOptions) -> _RotationDecision:
    if not options.auto_rotate_pages:
        return _RotationDecision()

    page = source_doc.load_page(page_index)
    fallback_correction = (360 - (int(page.rotation) % 360)) % 360
    fallback_decision = (
        _RotationDecision(
            correction_degrees=fallback_correction,
            detected_degrees=int(page.rotation) % 360,
            source="pdf_metadata",
            notes=("normalized embedded page rotation metadata",),
        )
        if fallback_correction in _ALLOWED_ROTATIONS and fallback_correction != 0
        else _RotationDecision()
    )

    try:
        detected_correction, notes = _detect_rotation_from_ocr_osd(source_doc, page_index, options)
    except Exception as exc:
        failure_note = f"rotation detection failed on page {page_index + 1}: {exc.__class__.__name__}"
        if fallback_decision.correction_degrees:
            return _RotationDecision(
                correction_degrees=fallback_decision.correction_degrees,
                detected_degrees=fallback_decision.detected_degrees,
                source=fallback_decision.source,
                notes=fallback_decision.notes + (failure_note,),
            )
        return _RotationDecision(notes=(failure_note,))

    if detected_correction is None:
        return fallback_decision

    return _RotationDecision(
        correction_degrees=detected_correction,
        detected_degrees=detected_correction,
        source="ocr_osd",
        notes=notes,
    )


def _detect_rotation_from_ocr_osd(
    source_doc: Any,
    page_index: int,
    options: PdfPreprocessOptions,
) -> tuple[int | None, tuple[str, ...]]:
    try:
        from PIL import Image
        import pytesseract
    except Exception:
        return None, ("rotation detection unavailable: Pillow or pytesseract missing",)

    fitz_mod = _require_fitz()
    page = source_doc.load_page(page_index)
    matrix = fitz_mod.Matrix(options.render_scale, options.render_scale)
    pixmap = page.get_pixmap(matrix=matrix, alpha=False)
    image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)

    try:
        osd_text = pytesseract.image_to_osd(image)
    except Exception as exc:
        raise RuntimeError(f"tesseract_osd_{exc.__class__.__name__}") from exc

    rotate_match = re.search(r"Rotate:\s+(\d+)", osd_text)
    confidence_match = re.search(r"Orientation confidence:\s+([0-9.]+)", osd_text)
    if not rotate_match:
        return None, ("rotation detection returned no rotate value",)

    detected_rotation = int(rotate_match.group(1)) % 360
    if detected_rotation not in _ALLOWED_ROTATIONS:
        return None, (f"rotation detection returned unsupported value {detected_rotation}",)

    if confidence_match is not None:
        confidence = float(confidence_match.group(1))
        if confidence < options.rotation_confidence_threshold:
            return None, (f"rotation detection confidence {confidence:.2f} below threshold",)

    if detected_rotation == 0:
        return 0, ("page already upright according to OCR orientation detection",)
    return detected_rotation, ("rotation derived from OCR orientation detection",)
