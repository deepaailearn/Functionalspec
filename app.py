import argparse

from spec_agent import SpecAgent


def write_queries(output_path: str, queries: list[str]) -> None:
    with open(output_path, "w", encoding="utf-8") as writer:
        for idx, query in enumerate(queries, start=1):
            writer.write(f"-- Query {idx}\n")
            writer.write(query)
            writer.write("\n\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SQL queries from a functional specification XLSX file.")
    parser.add_argument("input", help="Path to the XLSX functional spec file.")
    parser.add_argument("--output", "-o", default="generated_queries.txt", help="Output TXT file for generated SQL queries.")
    args = parser.parse_args()

    agent = SpecAgent()
    queries = agent.generate_sql_queries(args.input)
    write_queries(args.output, queries)
    print(f"Generated {len(queries)} SQL queries and saved to {args.output}")


if __name__ == "__main__":
    main()
