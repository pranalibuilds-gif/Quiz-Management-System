import csv
import io

from openpyxl import Workbook

from app.services.question_import_service import parse_csv, parse_xlsx, validate_row

HEADERS = [
    "question_text",
    "marks",
    "difficulty",
    "option_a",
    "option_b",
    "correct_option",
]


def test_csv_bom_and_blank_row_parsing() -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=HEADERS)
    writer.writeheader()
    writer.writerow(
        {
            "question_text": "What is 2+2?",
            "marks": "1",
            "difficulty": "easy",
            "option_a": "3",
            "option_b": "4",
            "correct_option": "B",
        }
    )
    writer.writerow({header: "" for header in HEADERS})

    _, rows = parse_csv(("﻿" + output.getvalue()).encode())

    assert len(rows) == 2
    assert rows[0][1]["question_text"] == "What is 2+2?"


def test_xlsx_parsing_and_validation() -> None:
    stream = io.BytesIO()
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(HEADERS)
    sheet.append(["Capital of France?", 2, "medium", "Paris", "Rome", "A"])
    workbook.save(stream)
    workbook.close()

    _, rows = parse_xlsx(stream.getvalue())
    parsed = validate_row(rows[0][1])

    assert parsed.marks == 2
    assert parsed.options == [("Paris", True), ("Rome", False)]
