"""Streamlit chatbot for the TestCaseGeneratorAgent.

Upload DDL and metadata sheets, chat to generate test case rows, and append
them to the output workbook.
"""

import io
from pathlib import Path

import streamlit as st

from agent import TestCaseGeneratorAgent
from test_case_generator import TEST_CASE_COLUMNS

OUTPUT_PATH = Path(__file__).resolve().parent / "outputs" / "test_cases.xlsx"


def get_agent() -> TestCaseGeneratorAgent:
    if "agent" not in st.session_state:
        st.session_state.agent = TestCaseGeneratorAgent()
    return st.session_state.agent


def initialize_state() -> None:
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("ddl_loaded", False)
    st.session_state.setdefault("metadata_loaded", False)
    st.session_state.setdefault("last_cases", [])


def add_message(role: str, text: str) -> None:
    st.session_state.messages.append({"role": role, "content": text})


def respond(prompt: str) -> str:
    agent = get_agent()
    lower = prompt.lower().strip()

    if any(word in lower for word in ["help", "what can you", "how do"]):
        return (
            "Upload a DDL (.sql) file and/or a metadata (.xlsx) sheet in the sidebar. "
            "Then ask me to 'build lineage' or 'generate test cases'. "
            "I append every generated batch to `outputs/test_cases.xlsx`."
        )

    if "lineage" in lower and any(w in lower for w in ["build", "create", "generate", "show"]):
        if not agent.ddl_tables and not agent.metadata.columns:
            return "Load a DDL or metadata sheet first, then ask me to build lineage."
        graph = agent.build_lineage(write_files=True)
        return (
            f"Built lineage with {len(graph.nodes)} column nodes across "
            f"{len(agent.ddl_tables)} DDL tables. Lineage files saved to the `lineage/` folder."
        )

    if any(word in lower for word in ["generate", "create", "produce", "build", "make", "append"]) and any(
        word in lower for word in ["test", "case", "cases", "row", "rows"]
    ):
        if not agent.ddl_tables and not agent.metadata.columns:
            return "Please upload a DDL or metadata sheet before generating test cases."
        if agent.lineage_graph is None:
            agent.build_lineage(write_files=True)
        cases = agent.generate_test_cases()
        agent.append_generated_rows(cases, OUTPUT_PATH)
        st.session_state.last_cases = cases
        return (
            f"Generated {len(cases)} test case rows and appended them to "
            f"`outputs/test_cases.xlsx`. Use the download button below."
        )

    if any(word in lower for word in ["show", "preview", "list", "sample"]):
        cases = st.session_state.last_cases
        if not cases:
            return "No test cases yet. Ask me to 'generate test cases' first."
        preview = "\n\n".join(
            f"{c.test_case_id} — {c.table_name}.{c.column_name} [{c.test_type}]: {c.description}"
            for c in cases[:5]
        )
        return f"First {min(5, len(cases))} test cases:\n\n{preview}"

    return (
        "I can build lineage and generate test case rows from your uploaded DDL and metadata. "
        "Try 'generate test cases' or type 'help'."
    )


def main() -> None:
    st.set_page_config(page_title="TestCaseGeneratorAgent", page_icon="🧪")
    st.title("TestCaseGeneratorAgent Chatbot")
    st.write(
        "Reads DDLs and metadata sheets, builds lineage, and appends generated "
        "test case rows to an output workbook."
    )
    initialize_state()
    agent = get_agent()

    with st.sidebar:
        st.header("Inputs")
        ddl_file = st.file_uploader("Database DDL (.sql)", type=["sql"])
        if ddl_file is not None and not st.session_state.ddl_loaded:
            text = ddl_file.getvalue().decode("utf-8", errors="ignore")
            tables = agent.load_ddl_text(text, source_name=ddl_file.name)
            st.session_state.ddl_loaded = True
            agent.lineage_graph = None
            st.success(f"Parsed {len(tables)} table(s) from {ddl_file.name}.")

        meta_file = st.file_uploader("Metadata sheet (.xlsx)", type=["xlsx"])
        if meta_file is not None and not st.session_state.metadata_loaded:
            model = agent.load_metadata_buffer(io.BytesIO(meta_file.getvalue()), source_name=meta_file.name)
            st.session_state.metadata_loaded = True
            agent.lineage_graph = None
            st.success(f"Loaded {len(model.columns)} metadata column(s).")

        instr_file = st.file_uploader("YAML instructions (.yml/.yaml)", type=["yml", "yaml"])
        if instr_file is not None:
            from yaml_loader import load_instruction_text

            agent.instructions = load_instruction_text(
                instr_file.getvalue().decode("utf-8", errors="ignore"), source_file=instr_file.name
            )
            agent.lineage_graph = None
            st.success(f"Loaded {len(agent.instructions.rules)} instruction rule(s).")

    for message in st.session_state.messages:
        st.chat_message(message["role"]).write(message["content"])

    user_input = st.chat_input(placeholder="Ask me to generate test cases from your inputs...")
    if user_input:
        add_message("user", user_input)
        reply = respond(user_input)
        add_message("assistant", reply)
        st.chat_message("user").write(user_input)
        st.chat_message("assistant").write(reply)

    if st.session_state.last_cases:
        st.markdown("### Latest generated test cases")
        st.dataframe(
            [dict(zip(TEST_CASE_COLUMNS, case.as_row())) for case in st.session_state.last_cases],
            use_container_width=True,
        )
        if OUTPUT_PATH.exists():
            st.download_button(
                label="Download test_cases.xlsx",
                data=OUTPUT_PATH.read_bytes(),
                file_name="test_cases.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )


if __name__ == "__main__":
    main()
