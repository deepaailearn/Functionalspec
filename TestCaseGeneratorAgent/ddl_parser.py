"""Parse SQL DDL files into structured table/column metadata."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<name>[`\"\[]?[\w.]+[`\"\]]?)\s*\((?P<body>.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)

_TYPE_RE = re.compile(r"^\s*(?P<type>[A-Za-z][\w]*(?:\s*\([^)]*\))?)")

_TABLE_LEVEL_KEYWORDS = (
    "PRIMARY KEY",
    "FOREIGN KEY",
    "CONSTRAINT",
    "UNIQUE",
    "CHECK",
    "KEY ",
    "INDEX",
)


@dataclass
class DDLColumn:
    name: str
    data_type: str = "unknown"
    nullable: bool = True
    is_primary_key: bool = False
    is_unique: bool = False
    default: Optional[str] = None
    references: Optional[str] = None  # "table(column)" when a foreign key
    length: Optional[int] = None
    precision: Optional[int] = None
    scale: Optional[int] = None

    def base_type(self) -> str:
        return re.sub(r"\s*\(.*\)", "", self.data_type).strip().lower()


@dataclass
class DDLTable:
    name: str
    columns: List[DDLColumn] = field(default_factory=list)
    primary_keys: List[str] = field(default_factory=list)
    foreign_keys: List[Dict[str, str]] = field(default_factory=list)
    source_file: Optional[str] = None

    def column(self, name: str) -> Optional[DDLColumn]:
        for col in self.columns:
            if col.name.lower() == name.lower():
                return col
        return None


def _clean_identifier(token: str) -> str:
    return token.strip().strip('`"[]').strip()


def _parse_type_details(data_type: str) -> Dict[str, Optional[int]]:
    match = re.search(r"\(([^)]*)\)", data_type)
    details: Dict[str, Optional[int]] = {"length": None, "precision": None, "scale": None}
    if not match:
        return details
    parts = [p.strip() for p in match.group(1).split(",") if p.strip().isdigit()]
    if len(parts) == 1:
        details["length"] = int(parts[0])
        details["precision"] = int(parts[0])
    elif len(parts) >= 2:
        details["precision"] = int(parts[0])
        details["scale"] = int(parts[1])
    return details


def _split_columns(body: str) -> List[str]:
    """Split a CREATE TABLE body on commas that are not inside parentheses."""
    segments: List[str] = []
    depth = 0
    current: List[str] = []
    for char in body:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            segments.append("".join(current))
            current = []
        else:
            current.append(char)
    if current:
        segments.append("".join(current))
    return [s.strip() for s in segments if s.strip()]


def _parse_table_constraint(segment: str, table: DDLTable) -> None:
    upper = segment.upper()
    if upper.startswith("PRIMARY KEY"):
        cols = re.findall(r"[`\"\[]?(\w+)[`\"\]]?", segment[len("PRIMARY KEY"):])
        for col in cols:
            table.primary_keys.append(col)
            column = table.column(col)
            if column:
                column.is_primary_key = True
                column.nullable = False
    elif "FOREIGN KEY" in upper:
        fk_match = re.search(
            r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+([`\"\[]?[\w.]+[`\"\]]?)\s*\(([^)]+)\)",
            segment,
            re.IGNORECASE,
        )
        if fk_match:
            local_col = _clean_identifier(fk_match.group(1).split(",")[0])
            ref_table = _clean_identifier(fk_match.group(2))
            ref_col = _clean_identifier(fk_match.group(3).split(",")[0])
            table.foreign_keys.append(
                {"column": local_col, "ref_table": ref_table, "ref_column": ref_col}
            )
            column = table.column(local_col)
            if column:
                column.references = f"{ref_table}({ref_col})"
    elif upper.startswith("UNIQUE"):
        cols = re.findall(r"[`\"\[]?(\w+)[`\"\]]?", segment[len("UNIQUE"):])
        for col in cols:
            column = table.column(col)
            if column:
                column.is_unique = True


def _parse_column(segment: str) -> Optional[DDLColumn]:
    tokens = segment.split(None, 1)
    if not tokens:
        return None
    name = _clean_identifier(tokens[0])
    remainder = tokens[1] if len(tokens) > 1 else ""

    type_match = _TYPE_RE.match(remainder)
    data_type = type_match.group("type").strip() if type_match else "unknown"
    upper = remainder.upper()

    details = _parse_type_details(data_type)
    column = DDLColumn(
        name=name,
        data_type=data_type,
        nullable="NOT NULL" not in upper,
        is_primary_key="PRIMARY KEY" in upper,
        is_unique="UNIQUE" in upper,
        length=details["length"],
        precision=details["precision"],
        scale=details["scale"],
    )
    if column.is_primary_key:
        column.nullable = False

    default_match = re.search(r"DEFAULT\s+([^\s,]+)", remainder, re.IGNORECASE)
    if default_match:
        column.default = default_match.group(1)

    ref_match = re.search(
        r"REFERENCES\s+([`\"\[]?[\w.]+[`\"\]]?)\s*\(([^)]+)\)", remainder, re.IGNORECASE
    )
    if ref_match:
        column.references = f"{_clean_identifier(ref_match.group(1))}({_clean_identifier(ref_match.group(2))})"
    return column


def parse_ddl_text(text: str, source_file: Optional[str] = None) -> List[DDLTable]:
    """Parse one or more CREATE TABLE statements from raw SQL text."""
    tables: List[DDLTable] = []
    # Strip line and block comments so they do not interfere with parsing.
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)

    for match in _CREATE_TABLE_RE.finditer(text):
        table = DDLTable(name=_clean_identifier(match.group("name")), source_file=source_file)
        segments = _split_columns(match.group("body"))
        constraint_segments: List[str] = []
        for segment in segments:
            if any(segment.upper().startswith(kw.strip()) for kw in _TABLE_LEVEL_KEYWORDS):
                constraint_segments.append(segment)
                continue
            column = _parse_column(segment)
            if column:
                table.columns.append(column)
        for segment in constraint_segments:
            _parse_table_constraint(segment, table)
        if not table.primary_keys:
            table.primary_keys = [c.name for c in table.columns if c.is_primary_key]
        tables.append(table)
    return tables


def parse_ddl_file(path: Union[str, Path]) -> List[DDLTable]:
    path = Path(path)
    return parse_ddl_text(path.read_text(encoding="utf-8"), source_file=str(path))


def parse_ddl_directory(directory: Union[str, Path]) -> List[DDLTable]:
    directory = Path(directory)
    tables: List[DDLTable] = []
    for sql_file in sorted(directory.glob("*.sql")):
        tables.extend(parse_ddl_file(sql_file))
    return tables
