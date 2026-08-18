"""Read metadata Excel sheets into structured table/column metadata."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

HEADER_SYNONYMS = {
    "table_name": ["table", "table name", "table_name", "entity", "object"],
    "column_name": ["column", "column name", "column_name", "field", "field name", "attribute"],
    "data_type": ["data type", "datatype", "type", "column type", "field type"],
    "business_name": ["business name", "logical name", "label", "friendly name"],
    "description": ["description", "definition", "comment", "notes", "remarks"],
    "nullable": ["nullable", "is nullable", "null", "mandatory", "required"],
    "is_key": ["key", "is key", "primary key", "pk", "unique"],
    "source_table": ["source table", "source_table", "src table", "origin table"],
    "source_column": ["source column", "source_column", "src column", "origin column"],
}


def normalize_header(header: Any) -> str:
    if header is None:
        return ""
    header_text = str(header).strip().lower()
    header_text = re.sub(r"[^a-z0-9]+", "_", header_text)
    return re.sub(r"_+", "_", header_text).strip("_")


@dataclass
class MetadataColumn:
    table_name: str
    column_name: str
    data_type: str = "unknown"
    business_name: str = ""
    description: str = ""
    nullable: Optional[bool] = None
    is_key: Optional[bool] = None
    source_table: str = ""
    source_column: str = ""

    def key(self) -> str:
        return f"{self.table_name}.{self.column_name}".lower()


@dataclass
class MetadataModel:
    columns: List[MetadataColumn] = field(default_factory=list)
    source_files: List[str] = field(default_factory=list)

    def tables(self) -> Dict[str, List[MetadataColumn]]:
        grouped: Dict[str, List[MetadataColumn]] = {}
        for column in self.columns:
            grouped.setdefault(column.table_name, []).append(column)
        return grouped

    def find(self, table_name: str, column_name: str) -> Optional[MetadataColumn]:
        target = f"{table_name}.{column_name}".lower()
        for column in self.columns:
            if column.key() == target:
                return column
        return None


def _to_bool(value: Any) -> Optional[bool]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().lower()
    if text in {"y", "yes", "true", "1", "not null", "mandatory", "required"}:
        return True
    if text in {"n", "no", "false", "0", "null", "nullable", "optional"}:
        return False
    return None


def _map_headers(columns: List[Any]) -> Dict[str, Any]:
    mapping: Dict[str, Any] = {}
    normalized = {normalize_header(c): c for c in columns}
    for canonical, synonyms in HEADER_SYNONYMS.items():
        candidates = {normalize_header(s) for s in synonyms} | {canonical}
        for norm_header, original in normalized.items():
            if norm_header in candidates:
                mapping[canonical] = original
                break
    return mapping


class MetadataReader:
    """Read one or many metadata workbooks describing tables and columns."""

    def read_workbook(self, path_or_buffer: Any, source_name: Optional[str] = None) -> MetadataModel:
        model = MetadataModel()
        if source_name:
            model.source_files.append(source_name)
        sheets = pd.read_excel(path_or_buffer, sheet_name=None, engine="openpyxl")
        for sheet_name, sheet in sheets.items():
            sheet = sheet.dropna(how="all")
            if sheet.empty:
                continue
            self._read_sheet(sheet, sheet_name, model)
        return model

    def read_files(self, paths: List[Union[str, Path]]) -> MetadataModel:
        merged = MetadataModel()
        for path in paths:
            path = Path(path)
            model = self.read_workbook(path, source_name=str(path))
            merged.columns.extend(model.columns)
            merged.source_files.extend(model.source_files)
        return merged

    def _read_sheet(self, sheet: pd.DataFrame, sheet_name: str, model: MetadataModel) -> None:
        headers = _map_headers(list(sheet.columns))
        if "column_name" not in headers:
            return
        table_col = headers.get("table_name")
        for _, row in sheet.iterrows():
            raw_column = row.get(headers["column_name"])
            if raw_column is None or (isinstance(raw_column, float) and pd.isna(raw_column)):
                continue
            column_name = str(raw_column).strip()
            if not column_name:
                continue
            table_name = sheet_name
            if table_col is not None:
                raw_table = row.get(table_col)
                if raw_table is not None and not (isinstance(raw_table, float) and pd.isna(raw_table)):
                    table_name = str(raw_table).strip() or sheet_name

            model.columns.append(
                MetadataColumn(
                    table_name=table_name,
                    column_name=column_name,
                    data_type=self._cell(row, headers.get("data_type"), "unknown"),
                    business_name=self._cell(row, headers.get("business_name")),
                    description=self._cell(row, headers.get("description")),
                    nullable=_to_bool(row.get(headers["nullable"])) if "nullable" in headers else None,
                    is_key=_to_bool(row.get(headers["is_key"])) if "is_key" in headers else None,
                    source_table=self._cell(row, headers.get("source_table")),
                    source_column=self._cell(row, headers.get("source_column")),
                )
            )

    @staticmethod
    def _cell(row: pd.Series, column: Optional[Any], default: str = "") -> str:
        if column is None:
            return default
        value = row.get(column)
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return default
        return str(value).strip()
