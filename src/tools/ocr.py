from ..schemas import ExtractTextInput, ExtractedText


def extract_text_ocr_image(path: str) -> ExtractedText:
    _input = ExtractTextInput(path=path)
    try:
        from PIL import Image
        import pytesseract
    except ImportError:
        return ExtractedText(
            text="",
            method="image_ocr",
            confidence=0.0,
            notes="missing dependency: Pillow or pytesseract",
            text_length=0,
        )

    try:
        image = Image.open(_input.path)
        text = pytesseract.image_to_string(image).strip()
        confidence = 0.4 if text else 0.0
        notes = "extracted via OCR (pytesseract)"
    except Exception as exc:
        text = ""
        confidence = 0.0
        notes = f"image OCR failed: {exc.__class__.__name__}"

    return ExtractedText(
        text=text,
        method="image_ocr",
        confidence=confidence,
        notes=notes,
        text_length=len(text),
    )
