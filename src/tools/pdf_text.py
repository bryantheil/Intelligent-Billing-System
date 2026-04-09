from ..schemas import ExtractTextInput, ExtractedText


def extract_text_pdf_textfirst(path: str) -> ExtractedText:
    _input = ExtractTextInput(path=path)
    text = ""
    notes = ""
    confidence = 0.0
    try:
        import fitz
    except ImportError:
        fitz = None

    if fitz is not None:
        try:
            doc = fitz.open(_input.path)
            chunks = []
            for page in doc:
                page_text = page.get_text("text") or ""
                if page_text:
                    chunks.append(page_text)
            doc.close()
            text = "\n".join(chunks).strip()
            if text:
                confidence = 0.6
            notes = "extracted via PyMuPDF"
            return ExtractedText(
                text=text,
                method="pdf_text_first_pymupdf",
                confidence=confidence,
                notes=notes,
                text_length=len(text),
            )
        except Exception as exc:
            notes = f"pymupdf text-first failed: {exc.__class__.__name__}"
            text = ""
            confidence = 0.0

    try:
        from pypdf import PdfReader
    except ImportError:
        notes = (notes + " missing dependency: pypdf").strip()
        return ExtractedText(
            text=text,
            method="pdf_text_first_pypdf",
            confidence=confidence,
            notes=notes,
            text_length=len(text),
        )

    try:
        reader = PdfReader(_input.path)
        chunks = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text:
                chunks.append(page_text)
        text = "\n".join(chunks).strip()
        if text:
            confidence = 0.5
        notes = "extracted via pypdf"
    except Exception as exc:
        notes = f"pypdf text-first failed: {exc.__class__.__name__}"
        text = ""
        confidence = 0.0

    return ExtractedText(
        text=text,
        method="pdf_text_first_pypdf",
        confidence=confidence,
        notes=notes,
        text_length=len(text),
    )


def extract_text_ocr_pdf(path: str) -> ExtractedText:
    _input = ExtractTextInput(path=path)
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError:
        return ExtractedText(
            text="",
            method="pdf_ocr",
            confidence=0.0,
            notes="missing dependency: pdf2image or pytesseract",
            text_length=0,
        )

    try:
        pages = convert_from_path(_input.path)
        chunks = []
        for page in pages:
            chunks.append(pytesseract.image_to_string(page))
        text = "\n".join(chunks).strip()
        confidence = 0.4 if text else 0.0
        notes = "extracted via OCR (pdf2image + pytesseract)"
    except Exception as exc:
        text = ""
        confidence = 0.0
        notes = f"pdf OCR failed: {exc.__class__.__name__}"

    return ExtractedText(
        text=text,
        method="pdf_ocr",
        confidence=confidence,
        notes=notes,
        text_length=len(text),
    )
