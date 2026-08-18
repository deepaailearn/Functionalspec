"""Generate functional test-case rows from lineage nodes and YAML rules."""

from dataclasses import asdict, dataclass, field
from typing import List, Optional

from lineage import LineageGraph, LineageNode
from prompt_manager import PromptManager
from yaml_loader import InstructionSet, TestRule

TEST_CASE_COLUMNS = [
    "TestCaseID",
    "TableName",
    "ColumnName",
    "TestType",
    "TestCategory",
    "Description",
    "TestSteps",
    "ExpectedResult",
    "Priority",
    "DataType",
    "LineageSource",
    "RuleID",
]


@dataclass
class TestCase:
    test_case_id: str
    table_name: str
    column_name: str
    test_type: str
    test_category: str
    description: str
    test_steps: str
    expected_result: str
    priority: str
    data_type: str
    lineage_source: str
    rule_id: str

    def as_row(self) -> List[str]:
        return [
            self.test_case_id,
            self.table_name,
            self.column_name,
            self.test_type,
            self.test_category,
            self.description,
            self.test_steps,
            self.expected_result,
            self.priority,
            self.data_type,
            self.lineage_source,
            self.rule_id,
        ]


@dataclass
class _Counter:
    prefix: str = "TC"
    value: int = 0
    width: int = 4

    def next(self) -> str:
        self.value += 1
        return f"{self.prefix}_{self.value:0{self.width}d}"


def _builtin_rules_for(node: LineageNode) -> List[TestRule]:
    """Fallback rules applied when a node has no YAML-driven matches."""
    rules: List[TestRule] = []
    if node.is_key:
        rules.append(TestRule(
            id="BUILTIN_UNIQUE", name="Uniqueness", test_type="Data Integrity",
            description=f"Verify {node.table}.{node.column} enforces uniqueness.",
            expected_result="Duplicate values are rejected.", priority="High",
        ))
    if not node.nullable:
        rules.append(TestRule(
            id="BUILTIN_NOT_NULL", name="Not Null", test_type="Validation",
            description=f"Verify {node.table}.{node.column} rejects null values.",
            expected_result="Null insert/update is rejected.", priority="High",
        ))
    if node.has_reference:
        rules.append(TestRule(
            id="BUILTIN_FK", name="Referential Integrity", test_type="Data Integrity",
            description=f"Verify {node.table}.{node.column} references {node.reference}.",
            expected_result="Orphan values are rejected.", priority="High",
        ))
    if node.has_default:
        rules.append(TestRule(
            id="BUILTIN_DEFAULT", name="Default Value", test_type="Validation",
            description=f"Verify {node.table}.{node.column} applies its default value.",
            expected_result="Default value is applied when omitted.", priority="Medium",
        ))
    rules.append(TestRule(
        id="BUILTIN_DATATYPE", name="Data Type", test_type="Validation",
        description=f"Verify {node.table}.{node.column} accepts valid {node.data_type} values and rejects invalid ones.",
        expected_result=f"Only valid {node.data_type} values are accepted.", priority="Medium",
    ))
    return rules


class TestCaseGenerator:
    def __init__(self, prompt_manager: Optional[PromptManager] = None):
        self.prompt_manager = prompt_manager

    def generate(
        self,
        graph: LineageGraph,
        instructions: Optional[InstructionSet] = None,
    ) -> List[TestCase]:
        counter = _Counter()
        rules_by_id = {rule.id: rule for rule in instructions.rules} if instructions else {}
        cases: List[TestCase] = []

        for node in graph.nodes:
            matched = [rules_by_id[rid] for rid in node.matched_rule_ids if rid in rules_by_id]
            if not matched:
                matched = _builtin_rules_for(node)
            for rule in matched:
                cases.append(self._build_case(counter.next(), node, rule))
        return cases

    def generate_for_nodes(
        self,
        nodes: List[LineageNode],
        instructions: Optional[InstructionSet] = None,
        start_index: int = 0,
    ) -> List[TestCase]:
        counter = _Counter(value=start_index)
        cases: List[TestCase] = []
        for node in nodes:
            matched: List[TestRule] = []
            if instructions:
                matched = [
                    rule for rule in instructions.rules
                    if rule.matches(
                        data_type=node.data_type, is_key=node.is_key,
                        nullable=node.nullable, has_default=node.has_default,
                        has_reference=node.has_reference,
                    )
                ]
            if not matched:
                matched = _builtin_rules_for(node)
            for rule in matched:
                cases.append(self._build_case(counter.next(), node, rule))
        return cases

    def _build_case(self, case_id: str, node: LineageNode, rule: TestRule) -> TestCase:
        description = rule.description or (
            f"Validate {node.table}.{node.column} for {rule.name}."
        )
        steps = self._render_steps(node, rule)
        expected = rule.expected_result or f"{rule.name} check passes for {node.column}."
        source = node.origin
        if node.reference:
            source = f"{node.origin} -> {node.reference}"

        if self.prompt_manager:
            rendered = self.prompt_manager.render(
                "test_case",
                table=node.table, column=node.column, data_type=node.data_type,
                rule_name=rule.name, test_type=rule.test_type,
                business_name=node.business_name, reference=node.reference,
            )
            if rendered:
                description = rendered

        return TestCase(
            test_case_id=case_id,
            table_name=node.table,
            column_name=node.column,
            test_type=rule.test_type,
            test_category=rule.name,
            description=description,
            test_steps=steps,
            expected_result=expected,
            priority=rule.priority,
            data_type=node.data_type,
            lineage_source=source,
            rule_id=rule.id,
        )

    def _render_steps(self, node: LineageNode, rule: TestRule) -> str:
        if rule.steps:
            return " | ".join(str(step) for step in rule.steps)
        default_steps = [
            f"Prepare test data for {node.table}.{node.column}.",
            f"Execute {rule.name} scenario against the column.",
            "Compare actual result with expected result.",
        ]
        return " | ".join(default_steps)


def cases_to_rows(cases: List[TestCase]) -> List[List[str]]:
    return [case.as_row() for case in cases]
