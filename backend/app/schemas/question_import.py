from pydantic import BaseModel


class ImportRowErrorOut(BaseModel):
    row_number: int
    error: str


class QuestionImportReportOut(BaseModel):
    total_rows: int
    imported_count: int
    skipped_count: int
    blank_rows_skipped: int
    errors: list[ImportRowErrorOut]
