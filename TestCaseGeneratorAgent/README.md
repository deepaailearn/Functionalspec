# TestCaseGeneratorAgent

A local agent that reads **metadata Excel sheets**, **YAML instruction files**, and
**database DDLs**, builds **lineage** across those inputs, and produces a final
**test case `.xlsx`** workbook. It also ships a **chatbot** that reads DDLs and
metadata sheets, generates test case rows, and appends them to the output workbook.

## Folder layout

```
TestCaseGeneratorAgent/
  agent.py                # TestCaseGeneratorAgent orchestrator
  ddl_parser.py           # parse CREATE TABLE DDL into tables/columns
  metadata_reader.py      # read metadata .xlsx sheets
  yaml_loader.py          # load YAML instruction/rule files
  lineage.py              # build lineage graph + write lineage files
  prompt_manager.py       # render prompt templates
  test_case_generator.py  # turn lineage + rules into test cases
  workbook_writer.py      # write / append test cases to .xlsx
  cli.py                  # command-line entry point
  chatbot.py              # Streamlit chatbot interface
  inputs/
    ddl/                  # *.sql database DDL files
    metadata/             # metadata *.xlsx sheets
    instructions/         # *.yml / *.yaml instruction files
  context/                # normalized snapshots of parsed inputs
  prompts/                # prompt templates
  lineage/                # generated lineage files (json + csv)
  outputs/                # final test case .xlsx workbooks
```

## Install

```bash
pip install -r requirements.txt
```

## CLI usage

Place inputs in `inputs/ddl`, `inputs/metadata`, and `inputs/instructions`, then:

```bash
python cli.py
```

Or point at explicit files/directories:

```bash
python cli.py --ddl inputs/ddl/sample_schema.sql \
              --metadata inputs/metadata \
              --instructions inputs/instructions/test_rules.yaml \
              --output outputs/test_cases.xlsx
```

## Chatbot

```bash
streamlit run chatbot.py
```

Upload a DDL and/or metadata sheet in the sidebar, then ask the agent to
"build lineage" or "generate test cases". Each generated batch is appended to
`outputs/test_cases.xlsx` and can be downloaded from the app.

## How it works

1. **Read inputs** — DDLs (columns, keys, foreign keys, defaults), metadata sheets
   (business names, nullability, source lineage), and YAML rules.
2. **Build lineage** — every column becomes a lineage node enriched from DDL and
   metadata, and each node is matched to the YAML rules that apply to it. Lineage
   files are written to `lineage/` as timestamped JSON and CSV.
3. **Generate test cases** — matched rules (or built-in fallback rules) produce
   test case rows with steps, expected results, priority, and the lineage source.
4. **Write output** — rows are written or appended to a styled `.xlsx` workbook.

## Programmatic use

```python
from agent import TestCaseGeneratorAgent

agent = TestCaseGeneratorAgent()
agent.load_ddls()          # inputs/ddl
agent.load_metadata()      # inputs/metadata
agent.load_instructions()  # inputs/instructions
agent.build_lineage()
cases = agent.generate_test_cases()
agent.write_output(cases)  # outputs/test_cases.xlsx
```
