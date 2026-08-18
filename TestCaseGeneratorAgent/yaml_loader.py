"""Load YAML instruction files that drive test-case generation."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Union

import yaml


@dataclass
class TestRule:
    id: str
    name: str
    test_type: str
    description: str = ""
    expected_result: str = ""
    priority: str = "Medium"
    applies_to: Dict[str, Any] = field(default_factory=dict)
    steps: List[str] = field(default_factory=list)

    def matches(self, *, data_type: str = "", is_key: bool = False,
                nullable: bool = True, has_default: bool = False,
                has_reference: bool = False) -> bool:
        criteria = self.applies_to or {}
        if not criteria:
            return True

        types = [t.lower() for t in criteria.get("data_types", [])]
        if types and not any(t in (data_type or "").lower() for t in types):
            return False
        if "is_key" in criteria and bool(criteria["is_key"]) != is_key:
            return False
        if "nullable" in criteria and bool(criteria["nullable"]) != nullable:
            return False
        if "has_default" in criteria and bool(criteria["has_default"]) != has_default:
            return False
        if "has_reference" in criteria and bool(criteria["has_reference"]) != has_reference:
            return False
        return True


@dataclass
class InstructionSet:
    settings: Dict[str, Any] = field(default_factory=dict)
    rules: List[TestRule] = field(default_factory=list)
    source_files: List[str] = field(default_factory=list)

    def merge(self, other: "InstructionSet") -> None:
        self.settings.update(other.settings)
        self.rules.extend(other.rules)
        self.source_files.extend(other.source_files)


def _rule_from_dict(data: Dict[str, Any], index: int) -> TestRule:
    return TestRule(
        id=str(data.get("id") or f"RULE_{index:03d}"),
        name=str(data.get("name") or data.get("id") or f"Rule {index}"),
        test_type=str(data.get("test_type") or data.get("type") or "Functional"),
        description=str(data.get("description", "")),
        expected_result=str(data.get("expected_result", "")),
        priority=str(data.get("priority", "Medium")),
        applies_to=dict(data.get("applies_to", {}) or {}),
        steps=list(data.get("steps", []) or []),
    )


def load_instruction_text(text: str, source_file: str = "") -> InstructionSet:
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ValueError("YAML instruction file must define a mapping at the top level.")

    instruction = InstructionSet(settings=dict(data.get("settings", {}) or {}))
    if source_file:
        instruction.source_files.append(source_file)
    for index, rule in enumerate(data.get("rules", []) or [], start=1):
        if isinstance(rule, dict):
            instruction.rules.append(_rule_from_dict(rule, index))
    return instruction


def load_instruction_file(path: Union[str, Path]) -> InstructionSet:
    path = Path(path)
    return load_instruction_text(path.read_text(encoding="utf-8"), source_file=str(path))


def load_instruction_directory(directory: Union[str, Path]) -> InstructionSet:
    directory = Path(directory)
    merged = InstructionSet()
    for yaml_file in sorted([*directory.glob("*.yml"), *directory.glob("*.yaml")]):
        merged.merge(load_instruction_file(yaml_file))
    return merged
