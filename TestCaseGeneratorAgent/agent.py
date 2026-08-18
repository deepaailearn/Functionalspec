"""TestCaseGeneratorAgent: orchestrates metadata, YAML, and DDL inputs into test cases."""

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional, Union

from ddl_parser import DDLTable, parse_ddl_directory, parse_ddl_file, parse_ddl_text
from lineage import LineageBuilder, LineageGraph, LineageNode, write_lineage_files
from metadata_reader import MetadataModel, MetadataReader
from prompt_manager import PromptManager
from test_case_generator import TestCase, TestCaseGenerator
from workbook_writer import TestCaseWorkbook
from yaml_loader import (
    InstructionSet,
    load_instruction_directory,
    load_instruction_file,
)

PathLike = Union[str, Path]


class TestCaseGeneratorAgent:
    """A local agent that turns DDLs, metadata sheets, and YAML rules into test cases.

    Folder layout under ``base_dir``:
      - ``inputs/ddl``      : ``*.sql`` database DDL files
      - ``inputs/metadata`` : metadata ``*.xlsx`` sheets
      - ``inputs/instructions`` : YAML instruction files
      - ``context``         : normalized snapshots of parsed inputs
      - ``prompts``         : prompt templates used for descriptions
      - ``lineage``         : generated lineage files
      - ``outputs``         : final test case ``.xlsx`` workbooks
    """

    def __init__(self, base_dir: Optional[PathLike] = None):
        self.base_dir = Path(base_dir) if base_dir else Path(__file__).resolve().parent
        self.inputs_dir = self.base_dir / "inputs"
        self.ddl_dir = self.inputs_dir / "ddl"
        self.metadata_dir = self.inputs_dir / "metadata"
        self.instructions_dir = self.inputs_dir / "instructions"
        self.context_dir = self.base_dir / "context"
        self.prompts_dir = self.base_dir / "prompts"
        self.lineage_dir = self.base_dir / "lineage"
        self.outputs_dir = self.base_dir / "outputs"

        for directory in (
            self.ddl_dir, self.metadata_dir, self.instructions_dir,
            self.context_dir, self.prompts_dir, self.lineage_dir, self.outputs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

        self.prompt_manager = PromptManager(self.prompts_dir)
        self.metadata_reader = MetadataReader()
        self.lineage_builder = LineageBuilder()
        self.generator = TestCaseGenerator(self.prompt_manager)

        self.ddl_tables: List[DDLTable] = []
        self.metadata: MetadataModel = MetadataModel()
        self.instructions: InstructionSet = InstructionSet()
        self.lineage_graph: Optional[LineageGraph] = None

    # ---- input loading -------------------------------------------------
    def load_ddls(self, source: Optional[PathLike] = None) -> List[DDLTable]:
        target = Path(source) if source else self.ddl_dir
        if target.is_dir():
            self.ddl_tables = parse_ddl_directory(target)
        else:
            self.ddl_tables = parse_ddl_file(target)
        return self.ddl_tables

    def load_ddl_text(self, text: str, source_name: str = "inline") -> List[DDLTable]:
        parsed = parse_ddl_text(text, source_file=source_name)
        self.ddl_tables.extend(parsed)
        return parsed

    def load_metadata(self, sources: Optional[Union[PathLike, List[PathLike]]] = None) -> MetadataModel:
        if sources is None:
            paths = sorted(self.metadata_dir.glob("*.xlsx"))
        elif isinstance(sources, (str, Path)):
            path = Path(sources)
            paths = sorted(path.glob("*.xlsx")) if path.is_dir() else [path]
        else:
            paths = [Path(p) for p in sources]
        self.metadata = self.metadata_reader.read_files(paths)
        return self.metadata

    def load_metadata_buffer(self, buffer: Any, source_name: str = "uploaded") -> MetadataModel:
        model = self.metadata_reader.read_workbook(buffer, source_name=source_name)
        self.metadata.columns.extend(model.columns)
        self.metadata.source_files.extend(model.source_files)
        return model

    def load_instructions(self, source: Optional[PathLike] = None) -> InstructionSet:
        target = Path(source) if source else self.instructions_dir
        if target.is_dir():
            self.instructions = load_instruction_directory(target)
        else:
            self.instructions = load_instruction_file(target)
        return self.instructions

    # ---- pipeline ------------------------------------------------------
    def build_lineage(self, write_files: bool = True) -> LineageGraph:
        self.lineage_graph = self.lineage_builder.build(
            self.ddl_tables, self.metadata, self.instructions
        )
        self._save_context()
        if write_files:
            write_lineage_files(self.lineage_graph, self.lineage_dir)
        return self.lineage_graph

    def generate_test_cases(self) -> List[TestCase]:
        if self.lineage_graph is None:
            self.build_lineage()
        assert self.lineage_graph is not None
        return self.generator.generate(self.lineage_graph, self.instructions)

    def write_output(
        self,
        cases: List[TestCase],
        output_path: Optional[PathLike] = None,
        append: bool = False,
    ) -> str:
        path = Path(output_path) if output_path else self.outputs_dir / "test_cases.xlsx"
        workbook = TestCaseWorkbook(path)
        return workbook.append(cases) if append else workbook.write(cases)

    def run(self, output_path: Optional[PathLike] = None) -> dict:
        """Execute the full pipeline using files already placed in the input folders."""
        if not self.ddl_tables:
            self.load_ddls()
        if not self.metadata.columns:
            try:
                self.load_metadata()
            except Exception:
                pass
        if not self.instructions.rules:
            try:
                self.load_instructions()
            except Exception:
                pass

        self.build_lineage(write_files=True)
        cases = self.generate_test_cases()
        output = self.write_output(cases, output_path)
        return {
            "tables": len(self.ddl_tables),
            "metadata_columns": len(self.metadata.columns),
            "rules": len(self.instructions.rules),
            "lineage_nodes": len(self.lineage_graph.nodes) if self.lineage_graph else 0,
            "test_cases": len(cases),
            "output": output,
        }

    # ---- chatbot helpers ----------------------------------------------
    def nodes_for_table(self, table_name: str) -> List[LineageNode]:
        if self.lineage_graph is None:
            self.build_lineage()
        assert self.lineage_graph is not None
        return [n for n in self.lineage_graph.nodes if n.table.lower() == table_name.lower()]

    def append_generated_rows(
        self,
        cases: List[TestCase],
        output_path: Optional[PathLike] = None,
    ) -> str:
        return self.write_output(cases, output_path, append=True)

    # ---- context persistence ------------------------------------------
    def _save_context(self) -> None:
        snapshot = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "ddl_tables": [
                {
                    "name": table.name,
                    "source_file": table.source_file,
                    "primary_keys": table.primary_keys,
                    "foreign_keys": table.foreign_keys,
                    "columns": [asdict(col) for col in table.columns],
                }
                for table in self.ddl_tables
            ],
            "metadata_columns": [asdict(col) for col in self.metadata.columns],
            "instruction_rules": [asdict(rule) for rule in self.instructions.rules],
        }
        context_file = self.context_dir / "context_latest.json"
        context_file.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
