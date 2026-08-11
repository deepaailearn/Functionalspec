import streamlit as st

from spec_agent import SpecAgent


def build_download_text(queries: list[str]) -> str:
    lines = []
    for idx, query in enumerate(queries, start=1):
        lines.append(f"-- Query {idx}")
        lines.append(query)
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    st.set_page_config(page_title="Functional Spec SQL Generator", page_icon="🧠")
    st.title("Functional Specification SQL Generator")
    st.write(
        "Upload an XLSX file describing fact and dimension tables, then generate 20 complex SQL queries for functional testing."
    )

    uploaded_file = st.file_uploader("Upload XLSX file", type=["xlsx"])
    if not uploaded_file:
        st.info("Upload a functional spec XLSX file to continue.")
        return

    agent = SpecAgent()
    try:
        queries = agent.generate_sql_queries(uploaded_file)
    except Exception as exc:
        st.error(f"Failed to parse the uploaded file: {exc}")
        return

    if not queries:
        st.warning("No SQL queries were generated. Check that the file contains table and column metadata.")
        return

    st.success(f"Generated {len(queries)} SQL queries.")
    for idx, query in enumerate(queries, start=1):
        st.markdown(f"**Query {idx}**")
        st.code(query, language="sql")

    download_text = build_download_text(queries)
    st.download_button(
        label="Download SQL queries as TXT",
        data=download_text,
        file_name="generated_queries.txt",
        mime="text/plain",
    )


if __name__ == "__main__":
    main()
