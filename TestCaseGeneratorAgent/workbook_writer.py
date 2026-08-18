"""Write and append generated test cases to an .xlsx workbook."""

from pathlib import Path
from typing import List, Union

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from test_case_generator import TEST_CASE_COLUMNS, TestCase

SHEET_NAME = "TestCases"
_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)


def _style_header(worksheet) -> None:
    for index, _ in enumerate(TEST_CASE_COLUMNS, start=1):
        cell = worksheet.cell(row=1, column=index)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT


def _autosize(worksheet) -> None:
    for index in range(1, len(TEST_CASE_COLUMNS) + 1):
        letter = get_column_letter(index)
        longest = max(
            (len(str(cell.value)) for cell in worksheet[letter] if cell.value is not None),
            default=10,
        )
        worksheet.column_dimensions[letter].width = min(max(longest + 2, 12), 60)


class TestCaseWorkbook:
    """Manage the output workbook, creating or appending test case rows."""

    def __init__(self, path: Union[str, Path]):
        self.path = Path(path)

    def existing_count(self) -> int:
        if not self.path.exists():
            return 0
        workbook = load_workbook(self.path, read_only=True)
        if SHEET_NAME not in workbook.sheetnames:
            return 0
        worksheet = workbook[SHEET_NAME]
        return max(worksheet.max_row - 1, 0)

    def write(self, cases: List[TestCase]) -> str:
        """Create a fresh workbook, overwriting any existing file."""
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = SHEET_NAME
        worksheet.append(TEST_CASE_COLUMNS)
        for case in cases:
            worksheet.append(case.as_row())
        _style_header(worksheet)
        _autosize(worksheet)
        worksheet.freeze_panes = "A2"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(self.path)
        return str(self.path)

    def append(self, cases: List[TestCase]) -> str:
        """Append rows to an existing workbook, creating it if absent."""
        if not self.path.exists():
            return self.write(cases)

        workbook = load_workbook(self.path)
        if SHEET_NAME not in workbook.sheetnames:
            worksheet = workbook.create_sheet(SHEET_NAME)
            worksheet.append(TEST_CASE_COLUMNS)
            _style_header(worksheet)
        else:
            worksheet = workbook[SHEET_NAME]

        for case in cases:
            worksheet.append(case.as_row())
        _autosize(worksheet)
        worksheet.freeze_panes = "A2"
        workbook.save(self.path)
        return str(self.path)
