"""Command-line entry point for the TestCaseGeneratorAgent."""

import argparse
from pathlib import Path

from agent import TestCaseGeneratorAgent


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate functional test cases from DDLs, metadata sheets, and YAML rules."
    )
    parser.add_argument("--base-dir", default=None, help="Agent workspace directory.")
    parser.add_argument("--ddl", default=None, help="DDL file or directory (defaults to inputs/ddl).")
    parser.add_argument("--metadata", default=None, help="Metadata xlsx file or directory.")
    parser.add_argument("--instructions", default=None, help="YAML instruction file or directory.")
    parser.add_argument("--output", "-o", default=None, help="Output test case .xlsx path.")
    args = parser.parse_args()

    agent = TestCaseGeneratorAgent(base_dir=args.base_dir)
    if args.ddl:
        agent.load_ddls(args.ddl)
    if args.metadata:
        agent.load_metadata(args.metadata)
    if args.instructions:
        agent.load_instructions(args.instructions)

    summary = agent.run(output_path=args.output)
    print("Test case generation complete:")
    for key, value in summary.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
