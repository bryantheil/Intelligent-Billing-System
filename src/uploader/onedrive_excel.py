from ..schemas import AppendRowsInput, UploadResult


def append_rows_onedrive_excel(
    file_id: str,
    sheet_name: str,
    rows: list,
) -> UploadResult:
    _input = AppendRowsInput(
        destination_id=file_id,
        sheet_name=sheet_name,
        rows=rows,
    )
    return UploadResult(
        success=True,
        row_count=len(_input.rows),
        message="stub: would append rows to OneDrive Excel",
    )


def ensure_sheet_exists_onedrive_excel(file_id: str, sheet_name: str) -> UploadResult:
    return UploadResult(
        success=True,
        row_count=0,
        message="stub: ensure sheet exists in OneDrive Excel",
    )
