from pathlib import Path

from ..schemas import DetectFileTypeInput, DetectFileTypeOutput, FileType


IMAGE_EXTS = {".jpg", ".jpeg", ".png"}


def detect_file_type(path: str) -> DetectFileTypeOutput:
    input_data = DetectFileTypeInput(path=path)
    suffix = Path(input_data.path).suffix.lower()
    if suffix == ".pdf":
        return DetectFileTypeOutput(file_type=FileType.PDF)
    if suffix in IMAGE_EXTS:
        return DetectFileTypeOutput(file_type=FileType.IMAGE)
    return DetectFileTypeOutput(file_type=FileType.UNKNOWN)
