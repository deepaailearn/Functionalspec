"""Build lineage across DDL columns, metadata sheets, and YAML rules."""

import csv
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Union

from ddl_parser import DDLColumn, DDLTable
from metadata_reader import MetadataColumn, MetadataModel
from yaml_loader import InstructionSet


@dataclass
class LineageNode:
    table: str
    column: str
    data_type: str
    nullable: bool
    is_key: bool
    has_default: bool
    has_reference: bool
    reference: str = ""
    ddl_source: str = ""
    metadata_source_table: str = ""
    metadata_source_column: str = ""
    business_name: str = ""
    description: str = ""
    matched_rule_ids: List[str] = field(default_factory=list)
    origin: str = "ddl"  # ddl, metadata, or both


@dataclass
class LineageGraph:
    nodes: List[LineageNode] = field(default_factory=list)
    generated_at: str = ""
    ddl_sources: List[str] = field(default_factory=list)
    metadata_sources: List[str] = field(default_factory=list)
    instruction_sources: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "generated_at": self.generated_at,
            "ddl_sources": self.ddl_sources,
            "metadata_sources": self.metadata_sources,
            "instruction_sources": self.instruction_sources,
            "node_count": len(self.nodes),
            "nodes": [asdict(node) for node in self.nodes],
        }


class LineageBuilder:
    def build(
        self,
        ddl_tables: List[DDLTable],
        metadata: Optional[MetadataModel] = None,
        instructions: Optional[InstructionSet] = None,
    ) -> LineageGraph:
        metadata = metadata or MetadataModel()
        graph = LineageGraph(
            generated_at=datetime.now(timezone.utc).isoformat(),
            ddl_sources=sorted({t.source_file for t in ddl_tables if t.source_file}),
            metadata_sources=list(metadata.source_files),
            instruction_sources=list(instructions.source_files) if instructions else [],
        )

        seen: Dict[str, LineageNode] = {}
        for table in ddl_tables:
            for column in table.columns:
                node = self._node_from_ddl(table, column)
                meta = metadata.find(table.name, column.name)
                if meta:
                    self._enrich_from_metadata(node, meta)
                    node.origin = "both"
                seen[f"{table.name}.{column.name}".lower()] = node

        # Metadata columns that have no matching DDL column still get lineage nodes.
        for meta in metadata.columns:
            key = meta.key()
            if key in seen:
                continue
            seen[key] = self._node_from_metadata(meta)

        for node in seen.values():
            if instructions:
                node.matched_rule_ids = [
                    rule.id
                    for rule in instructions.rules
                    if rule.matches(
                        data_type=node.data_type,
                        is_key=node.is_key,
                        nullable=node.nullable,
                        has_default=node.has_default,
                        has_reference=node.has_reference,
                    )
                ]
            graph.nodes.append(node)
        return graph

    @staticmethod
    def _node_from_ddl(table: DDLTable, column: DDLColumn) -> LineageNode:
        return LineageNode(
            table=table.name,
            column=column.name,
            data_type=column.data_type,
            nullable=column.nullable,
            is_key=column.is_primary_key or column.is_unique,
            has_default=column.default is not None,
            has_reference=column.references is not None,
            reference=column.references or "",
            ddl_source=table.source_file or "",
            origin="ddl",
        )

    @staticmethod
    def _node_from_metadata(meta: MetadataColumn) -> LineageNode:
        return LineageNode(
            table=meta.table_name,
            column=meta.column_name,
            data_type=meta.data_type,
            nullable=True if meta.nullable is None else meta.nullable,
            is_key=bool(meta.is_key),
            has_default=False,
            has_reference=bool(meta.source_table),
            reference=f"{meta.source_table}({meta.source_column})" if meta.source_table else "",
            metadata_source_table=meta.source_table,
            metadata_source_column=meta.source_column,
            business_name=meta.business_name,
            description=meta.description,
            origin="metadata",
        )

    @staticmethod
    def _enrich_from_metadata(node: LineageNode, meta: MetadataColumn) -> None:
        node.business_name = meta.business_name or node.business_name
        node.description = meta.description or node.description
        node.metadata_source_table = meta.source_table
        node.metadata_source_column = meta.source_column
        if meta.nullable is not None:
            node.nullable = meta.nullable
        if meta.is_key is not None:
            node.is_key = node.is_key or meta.is_key
        if meta.source_table and not node.reference:
            node.reference = f"{meta.source_table}({meta.source_column})"
            node.has_reference = True


def write_lineage_files(graph: LineageGraph, lineage_dir: Union[str, Path]) -> Dict[str, str]:
    """Write JSON and CSV lineage files; returns the paths written."""
    lineage_dir = Path(lineage_dir)
    lineage_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = lineage_dir / f"lineage_{stamp}.json"
    json_path.write_text(json.dumps(graph.to_dict(), indent=2), encoding="utf-8")

    csv_path = lineage_dir / f"lineage_{stamp}.csv"
    fieldnames = [
        "table", "column", "data_type", "nullable", "is_key", "has_default",
        "has_reference", "reference", "origin", "ddl_source",
        "metadata_source_table", "metadata_source_column",
        "business_name", "description", "matched_rule_ids",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for node in graph.nodes:
            row = asdict(node)
            row["matched_rule_ids"] = ";".join(node.matched_rule_ids)
            writer.writerow({key: row.get(key, "") for key in fieldnames})

    latest = lineage_dir / "lineage_latest.json"
    latest.write_text(json.dumps(graph.to_dict(), indent=2), encoding="utf-8")

    return {"json": str(json_path), "csv": str(csv_path), "latest": str(latest)}
