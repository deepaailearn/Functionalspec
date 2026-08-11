import re
from collections import defaultdict
from typing import Any, Dict, List, Optional

import pandas as pd

HEADER_SYNONYMS = {
    "table_name": ["table", "table name", "table_name", "entity"],
    "column_name": ["column", "column name", "column_name", "field", "field name", "attribute"],
    "data_type": ["data type", "datatype", "type", "column type", "field type"],
    "table_type": ["table type", "role", "table_role", "category", "table category"],
    "business_name": ["business name", "logical name", "label", "description"],
}

NUMERIC_HINTS = ["amount", "price", "cost", "qty", "quantity", "sales", "revenue", "total", "count", "metric"]
DATE_HINTS = ["date", "dt", "timestamp", "ts", "created", "updated", "event_date", "order_date"]
FACT_HINTS = ["fact", "transaction", "activity", "measure"]
DIM_HINTS = ["dim", "dimension", "lookup", "reference", "master"]
KEY_SUFFIXES = ["_id", "_key", "code", "key"]


def normalize_header(header: Any) -> str:
    if header is None:
        return ""
    header_text = str(header).strip().lower()
    header_text = re.sub(r"[^a-z0-9]+", "_", header_text)
    header_text = re.sub(r"_+", "_", header_text)
    return header_text.strip("_")


def match_header(header: str) -> Optional[str]:
    normalized = normalize_header(header)
    for canonical, synonyms in HEADER_SYNONYMS.items():
        if normalized == canonical:
            return canonical
        if normalized in [normalize_header(s) for s in synonyms]:
            return canonical
    return None


def looks_like_fact(name: str) -> bool:
    lower = name.lower()
    return any(token in lower for token in FACT_HINTS)


def looks_like_dim(name: str) -> bool:
    lower = name.lower()
    return any(token in lower for token in DIM_HINTS)


def is_date_column(name: str) -> bool:
    return any(token in name.lower() for token in DATE_HINTS)


def is_numeric_column(name: str, data_type: str = "") -> bool:
    lower_name = name.lower()
    if any(token in lower_name for token in NUMERIC_HINTS):
        return True
    lower_dtype = str(data_type).lower()
    return any(token in lower_dtype for token in ["int", "decimal", "numeric", "float", "double", "number"])


def choose_name(candidates: List[str], default: Optional[str] = None) -> Optional[str]:
    return candidates[0] if candidates else default


def choose_by_hint(columns: List[Any], hints: List[str]) -> Optional[Any]:
    for hint in hints:
        for column in columns:
            name = column.name if hasattr(column, "name") else str(column)
            if hint in name.lower():
                return column
    return None


class ColumnSpec:
    def __init__(self, name: str, data_type: str = "unknown", business_name: str = ""):
        self.name = name.strip()
        self.data_type = data_type.strip() if isinstance(data_type, str) else str(data_type)
        self.business_name = business_name.strip() if isinstance(business_name, str) else str(business_name)

    def is_key(self) -> bool:
        lower = self.name.lower()
        return any(lower.endswith(suffix) for suffix in KEY_SUFFIXES) or lower == "id"

    def is_date(self) -> bool:
        return is_date_column(self.name)

    def is_numeric(self) -> bool:
        return is_numeric_column(self.name, self.data_type)


class TableSpec:
    def __init__(self, name: str):
        self.name = name.strip()
        self.columns: List[ColumnSpec] = []
        self.table_type: str = "unknown"

    def add_column(self, column: ColumnSpec):
        if column.name and column.name not in [c.name for c in self.columns]:
            self.columns.append(column)

    def get_columns(self) -> List[str]:
        return [col.name for col in self.columns]

    def numeric_columns(self) -> List[ColumnSpec]:
        return [col for col in self.columns if col.is_numeric()]

    def date_columns(self) -> List[ColumnSpec]:
        return [col for col in self.columns if col.is_date()]

    def key_columns(self) -> List[ColumnSpec]:
        return [col for col in self.columns if col.is_key()]

    def choose_measure(self) -> Optional[ColumnSpec]:
        columns = self.numeric_columns()
        if not columns:
            return None
        for hint in NUMERIC_HINTS:
            for col in columns:
                if hint in col.name.lower():
                    return col
        return columns[0]

    def choose_date(self) -> Optional[ColumnSpec]:
        date_cols = self.date_columns()
        if date_cols:
            return date_cols[0]
        return None

    def mark_table_type(self, detected: str):
        if self.table_type == "unknown":
            self.table_type = detected


class SpecAgent:
    def __init__(self):
        self.tables: Dict[str, TableSpec] = {}

    def load_spec(self, path_or_buffer: Any) -> Dict[str, TableSpec]:
        self.tables = {}
        xl = pd.read_excel(path_or_buffer, sheet_name=None, engine="openpyxl")

        for sheet_name, sheet in xl.items():
            sheet = sheet.dropna(how="all")
            if sheet.empty:
                continue

            headers = {normalize_header(c): c for c in sheet.columns}
            has_table = any(key in headers for key in ["table_name", "column_name"])

            if has_table:
                table_col = headers.get("table_name")
                column_col = headers.get("column_name")
                dtype_col = headers.get("data_type")
                table_type_col = headers.get("table_type")
                business_name_col = headers.get("business_name")

                for _, row in sheet.iterrows():
                    raw_table = row.get(table_col, "") if table_col is not None else ""
                    raw_column = row.get(column_col, "") if column_col is not None else ""
                    if pd.isna(raw_table) or pd.isna(raw_column):
                        continue
                    table_name = str(raw_table).strip()
                    column_name = str(raw_column).strip()
                    if not table_name or not column_name:
                        continue

                    data_type = row.get(dtype_col, "") if dtype_col is not None else ""
                    business_name = row.get(business_name_col, "") if business_name_col is not None else ""
                    table_type = row.get(table_type_col, "") if table_type_col is not None else ""

                    table = self.tables.setdefault(table_name, TableSpec(table_name))
                    if isinstance(table_type, str) and table_type.strip():
                        lower_type = table_type.strip().lower()
                        if looks_like_fact(lower_type):
                            table.mark_table_type("fact")
                        elif looks_like_dim(lower_type):
                            table.mark_table_type("dimension")

                    if looks_like_fact(table_name):
                        table.mark_table_type("fact")
                    elif looks_like_dim(table_name):
                        table.mark_table_type("dimension")

                    table.add_column(ColumnSpec(column_name, str(data_type), str(business_name)))
            else:
                table = self.tables.setdefault(sheet_name, TableSpec(sheet_name))
                for column_name in sheet.columns:
                    if pd.isna(column_name):
                        continue
                    table.add_column(ColumnSpec(str(column_name)))

                if looks_like_fact(sheet_name):
                    table.mark_table_type("fact")
                elif looks_like_dim(sheet_name):
                    table.mark_table_type("dimension")

        self._infer_table_roles()
        return self.tables

    def _infer_table_roles(self):
        for table in self.tables.values():
            if table.table_type != "unknown":
                continue
            if any(looks_like_fact(col.name) for col in table.columns):
                table.table_type = "fact"
            elif any(looks_like_dim(col.name) for col in table.columns):
                table.table_type = "dimension"
            elif any(col.is_numeric() for col in table.columns):
                table.table_type = "fact"
            else:
                table.table_type = "dimension"

    def _infer_relationships(self) -> List[Dict[str, str]]:
        facts = [t for t in self.tables.values() if t.table_type == "fact"]
        dims = [t for t in self.tables.values() if t.table_type == "dimension"]
        relations = []

        for dim in dims:
            dim_pk = choose_by_hint(dim.columns, ["id", "key", "code"]) or dim.key_columns()
            if isinstance(dim_pk, list):
                dim_pk = dim_pk[0] if dim_pk else None
            if dim_pk is None and dim.columns:
                dim_pk = dim.columns[0]

            if dim_pk is None:
                continue

            for fact in facts:
                if fact.name == dim.name:
                    continue
                fk = choose_by_hint(fact.columns, [dim_pk.name, f"{dim.name}_id", f"{dim.name}_key"]) or choose_by_hint(
                    fact.columns, ["*_id", "*_key"]
                )
                if fk is None:
                    fk = next((col for col in fact.columns if col.is_key() and col.name.lower() != "id"), None)
                if fk is None:
                    fk = next((col for col in fact.columns if col.name.lower() == dim_pk.name.lower()), None)
                if fk is not None:
                    relations.append({
                        "fact": fact.name,
                        "dimension": dim.name,
                        "fact_key": fk.name,
                        "dim_key": dim_pk.name,
                    })
        if not relations and len(self.tables) > 1:
            all_tables = list(self.tables.values())
            for fact, dim in zip(all_tables, all_tables[1:]):
                if fact.name != dim.name and fact.columns and dim.columns:
                    relations.append({
                        "fact": fact.name,
                        "dimension": dim.name,
                        "fact_key": fact.columns[0].name,
                        "dim_key": dim.columns[0].name,
                    })
        return relations

    def _quote(self, value: str) -> str:
        if ":" in value or " " in value or "-" in value:
            return f'"{value}"'
        return value

    def _join_clause(self, relation: Dict[str, str]) -> str:
        dim = relation["dimension"]
        fact_key = relation["fact_key"]
        dim_key = relation["dim_key"]
        return f"JOIN {self._quote(dim)} d ON f.{self._quote(fact_key)} = d.{self._quote(dim_key)}"

    def generate_sql_queries(self, path_or_buffer: Any) -> List[str]:
        self.load_spec(path_or_buffer)
        tables = list(self.tables.values())
        if not tables:
            return ["-- No tables detected in the uploaded specification file."]

        facts = [t for t in tables if t.table_type == "fact"]
        dims = [t for t in tables if t.table_type == "dimension"]
        if not facts:
            facts = tables
        if not dims:
            dims = [t for t in tables if t not in facts]
        relations = self._infer_relationships()

        primary_fact = facts[0]
        primary_dim = dims[0] if dims else None
        measure = primary_fact.choose_measure()
        date_col = primary_fact.choose_date() or (primary_dim.choose_date() if primary_dim else None)
        join_clause = ""
        dimension_field = None
        relation = None
        if relations:
            relation = relations[0]
            join_clause = self._join_clause(relation)
            dim_table = self.tables[relation["dimension"]]
            dimension_field = choose_by_hint(dim_table.columns, ["name", "description", "category", "type"]) or dim_table.columns[0]

        queries: List[str] = []
        clean_table = lambda t: self._quote(t.name)
        clean_col = lambda c: self._quote(c.name if isinstance(c, ColumnSpec) else str(c))

        def add(query: str):
            queries.append(re.sub(r"\s+", " ", query).strip())

        if primary_dim and measure and dimension_field and join_clause:
            add(
                f"SELECT d.{clean_col(dimension_field)}, COUNT(*) AS row_count, SUM(f.{clean_col(measure)}) AS total_{clean_col(measure)} "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"WHERE f.{clean_col(date_col) if date_col else clean_col(primary_fact.columns[0])} >= '2024-01-01' "
                f"GROUP BY d.{clean_col(dimension_field)} ORDER BY total_{clean_col(measure)} DESC LIMIT 20;"
            )
        else:
            add(
                f"SELECT COUNT(*) AS row_count, SUM({clean_col(measure) if measure else clean_col(primary_fact.columns[0])}) AS total_value "
                f"FROM {clean_table(primary_fact)};"
            )

        if primary_dim and measure and join_clause:
            add(
                f"WITH top_dimensions AS ("
                f" SELECT d.{clean_col(dimension_field)} AS dimension_value, SUM(f.{clean_col(measure)}) AS total_value "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"GROUP BY d.{clean_col(dimension_field)} ORDER BY total_value DESC LIMIT 10) "
                f"SELECT dimension_value, total_value, RANK() OVER (ORDER BY total_value DESC) AS rank_position FROM top_dimensions;"
            )

        if join_clause and primary_dim and primary_fact.columns and relation:
            date_filter = f"f.{clean_col(date_col)} BETWEEN '2024-01-01' AND '2024-12-31'" if date_col else "1=1"
            add(
                f"SELECT d.{clean_col(dimension_field)}, COUNT(DISTINCT f.{clean_col(primary_fact.columns[0])}) AS unique_keys, "
                f"AVG(f.{clean_col(measure)}) AS avg_{clean_col(measure)} "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"WHERE {date_filter} GROUP BY d.{clean_col(dimension_field)} "
                f"HAVING AVG(f.{clean_col(measure)}) > 0 ORDER BY unique_keys DESC;"
            )

        if date_col and primary_fact.columns:
            date_name = clean_col(date_col)
            add(
                f"SELECT DATE_TRUNC('month', f.{date_name}) AS month_period, SUM(f.{clean_col(measure)}) AS monthly_sum, "
                f"LAG(SUM(f.{clean_col(measure)})) OVER (ORDER BY DATE_TRUNC('month', f.{date_name})) AS previous_month, "
                f"SUM(f.{clean_col(measure)}) - LAG(SUM(f.{clean_col(measure)})) OVER (ORDER BY DATE_TRUNC('month', f.{date_name})) AS month_diff "
                f"FROM {clean_table(primary_fact)} f "
                f"GROUP BY DATE_TRUNC('month', f.{date_name}) ORDER BY month_period;"
            )

        if primary_fact.columns and len(primary_fact.columns) >= 3:
            c1, c2 = primary_fact.columns[0], primary_fact.columns[1]
            add(
                f"SELECT f.{clean_col(c1)}, f.{clean_col(c2)}, CASE WHEN f.{clean_col(measure)} > 0 THEN 'positive' ELSE 'non_positive' END AS value_category, "
                f"SUM(f.{clean_col(measure)}) AS total_value "
                f"FROM {clean_table(primary_fact)} f "
                f"GROUP BY f.{clean_col(c1)}, f.{clean_col(c2)}, value_category "
                f"ORDER BY total_value DESC LIMIT 25;"
            )

        if relation and len(self.tables) >= 2 and primary_dim and len(primary_dim.columns) >= 1:
            second_dim = self.tables[list(self.tables.keys())[1]]
            if second_dim.name != primary_dim.name and second_dim.columns:
                add(
                    f"SELECT d1.{clean_col(dimension_field)} AS dim1_value, d2.{clean_col(second_dim.columns[0])} AS dim2_value, "
                    f"SUM(f.{clean_col(measure)}) AS measure_sum "
                    f"FROM {clean_table(primary_fact)} f "
                    f"JOIN {clean_table(primary_dim)} d1 ON f.{clean_col(relation['fact_key'])} = d1.{clean_col(relation['dim_key'])} "
                    f"JOIN {clean_table(second_dim)} d2 ON f.{clean_col(second_dim.columns[0])} = d2.{clean_col(second_dim.columns[0])} "
                    f"GROUP BY d1.{clean_col(dimension_field)}, d2.{clean_col(second_dim.columns[0])} "
                    f"ORDER BY measure_sum DESC LIMIT 20;"
                )

        if primary_fact.columns and len(primary_fact.columns) >= 1:
            add(
                f"SELECT f.{clean_col(primary_fact.columns[0])}, COUNT(*) AS count_rows, "
                f"SUM(f.{clean_col(measure)}) AS total_measure, "
                f"COUNT(DISTINCT f.{clean_col(primary_fact.columns[1]) if len(primary_fact.columns) > 1 else primary_fact.columns[0].name}) AS distinct_count "
                f"FROM {clean_table(primary_fact)} f "
                f"GROUP BY f.{clean_col(primary_fact.columns[0])} "
                f"HAVING SUM(f.{clean_col(measure)}) > 0 ORDER BY total_measure DESC LIMIT 20;"
            )

        if primary_dim and relation and join_clause:
            add(
                f"SELECT d.{clean_col(dimension_field)}, SUM(case when f.{clean_col(measure)} > 0 then f.{clean_col(measure)} else 0 end) AS positive_total, "
                f"SUM(case when f.{clean_col(measure)} <= 0 then f.{clean_col(measure)} else 0 end) AS non_positive_total "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"GROUP BY d.{clean_col(dimension_field)} ORDER BY positive_total DESC LIMIT 20;"
            )

        if primary_fact.columns and len(primary_fact.columns) >= 2:
            add(
                f"SELECT f.{clean_col(primary_fact.columns[0])}, f.{clean_col(primary_fact.columns[1])}, "
                f"ROW_NUMBER() OVER (PARTITION BY f.{clean_col(primary_fact.columns[0])} ORDER BY f.{clean_col(measure)} DESC) AS row_rank "
                f"FROM {clean_table(primary_fact)} f "
                f"WHERE f.{clean_col(measure)} IS NOT NULL;"
            )

        if dimension_field and join_clause:
            add(
                f"SELECT d.{clean_col(dimension_field)}, COUNT(*) AS fact_rows, "
                f"MIN(f.{clean_col(measure)}) AS min_measure, MAX(f.{clean_col(measure)}) AS max_measure "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"GROUP BY d.{clean_col(dimension_field)} "
                f"ORDER BY fact_rows DESC LIMIT 20;"
            )

        if date_col and primary_fact.columns:
            add(
                f"SELECT f.{clean_col(primary_fact.columns[0])}, f.{date_name}, f.{clean_col(measure)}, "
                f"SUM(f.{clean_col(measure)}) OVER (PARTITION BY f.{clean_col(primary_fact.columns[0])} ORDER BY f.{date_name} ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS moving_7_day_sum "
                f"FROM {clean_table(primary_fact)} f "
                f"WHERE f.{date_name} >= '2024-01-01' ORDER BY f.{date_name} DESC LIMIT 50;"
            )

        if primary_fact.columns and len(primary_fact.columns) >= 3 and dimension_field and join_clause:
            add(
                f"WITH ranked_data AS ("
                f" SELECT f.{clean_col(primary_fact.columns[0])}, d.{clean_col(dimension_field)} AS dim_value, "
                f"RANK() OVER (PARTITION BY d.{clean_col(dimension_field)} ORDER BY f.{clean_col(measure)} DESC) AS rank_within_dim "
                f"FROM {clean_table(primary_fact)} f {join_clause}) "
                f"SELECT * FROM ranked_data WHERE rank_within_dim <= 5 ORDER BY dim_value, rank_within_dim;"
            )

        if primary_fact.columns and len(primary_fact.columns) >= 4:
            add(
                f"SELECT f.{clean_col(primary_fact.columns[0])}, f.{clean_col(primary_fact.columns[1])}, f.{clean_col(primary_fact.columns[2])}, "
                f"SUM(f.{clean_col(measure)}) AS sum_measure "
                f"FROM {clean_table(primary_fact)} f "
                f"GROUP BY ROLLUP (f.{clean_col(primary_fact.columns[0])}, f.{clean_col(primary_fact.columns[1])}, f.{clean_col(primary_fact.columns[2])}) "
                f"ORDER BY f.{clean_col(primary_fact.columns[0])} NULLS LAST, f.{clean_col(primary_fact.columns[1])} NULLS LAST;"
            )

        if primary_dim and relation:
            add(
                f"SELECT d.{clean_col(dimension_field)}, COUNT(1) AS fact_count "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"WHERE EXISTS (SELECT 1 FROM {clean_table(primary_dim)} d2 WHERE d2.{clean_col(relation['dim_key'])} = f.{clean_col(relation['fact_key'])} AND d2.{clean_col(relation['dim_key'])} IS NOT NULL) "
                f"GROUP BY d.{clean_col(dimension_field)} ORDER BY fact_count DESC LIMIT 20;"
            )

        if primary_fact.columns:
            add(
                f"SELECT f.{clean_col(primary_fact.columns[0])}, CASE WHEN f.{clean_col(measure)} > 0 THEN 'gain' ELSE 'loss' END AS status, "
                f"SUM(f.{clean_col(measure)}) AS total_value "
                f"FROM {clean_table(primary_fact)} f "
                f"GROUP BY f.{clean_col(primary_fact.columns[0])}, status ORDER BY total_value DESC LIMIT 20;"
            )

        if primary_dim and dimension_field and join_clause:
            add(
                f"SELECT d.{clean_col(dimension_field)}, COUNT(DISTINCT f.{clean_col(primary_fact.columns[0])}) AS unique_items, "
                f"SUM(f.{clean_col(measure)}) AS total_metric "
                f"FROM {clean_table(primary_fact)} f {join_clause} "
                f"WHERE d.{clean_col(dimension_field)} IS NOT NULL "
                f"GROUP BY d.{clean_col(dimension_field)} "
                f"ORDER BY unique_items DESC LIMIT 20;"
            )

        if len(queries) < 20 and primary_fact.columns:
            counter = len(queries) + 1
            while len(queries) < 20:
                add(
                    f"SELECT f.{clean_col(primary_fact.columns[0])}, SUM(f.{clean_col(measure)}) AS measure_sum, "
                    f"COUNT(*) AS total_rows FROM {clean_table(primary_fact)} f "
                    f"GROUP BY f.{clean_col(primary_fact.columns[0])} ORDER BY measure_sum DESC LIMIT {20 - len(queries)};"
                )
                counter += 1

        return queries[:20]
