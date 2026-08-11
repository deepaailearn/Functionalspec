import streamlit as st

from spec_agent import SpecAgent


def initialize_state():
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "uploaded_file" not in st.session_state:
        st.session_state.uploaded_file = None
    if "queries" not in st.session_state:
        st.session_state.queries = []
    if "error" not in st.session_state:
        st.session_state.error = None


def append_user_message(text: str) -> None:
    st.session_state.messages.append({"role": "user", "content": text})


def append_agent_message(text: str) -> None:
    st.session_state.messages.append({"role": "assistant", "content": text})


def generate_agent_response(prompt: str) -> str:
    lower = prompt.lower().strip()
    if not st.session_state.uploaded_file:
        if any(word in lower for word in ["upload", "file", "spec", "xlsx"]):
            return "Please upload your functional spec XLSX file first. After upload, ask me to generate SQL queries in plain language."
        return "Upload your functional spec XLSX file first, then ask a natural-language question such as 'Please generate SQL queries from this spec.'"

    if any(word in lower for word in ["generate", "create", "produce", "build", "make"]) and any(word in lower for word in ["sql", "queries", "query", "test"]):
        try:
            agent = SpecAgent()
            st.session_state.queries = agent.generate_sql_queries(st.session_state.uploaded_file)
            if not st.session_state.queries:
                return "I loaded the file, but I couldn't generate any queries. Please check the uploaded spec format."
            return f"I generated {len(st.session_state.queries)} SQL queries from your specification. Use the download button below to save them to TXT."
        except Exception as exc:
            st.session_state.error = str(exc)
            return f"I could not parse the file: {exc}"

    if st.session_state.queries:
        if any(word in lower for word in ["preview", "show", "list", "sample", "first"]):
            sample = "\n\n".join(f"Query {i+1}: {q}" for i, q in enumerate(st.session_state.queries[:5]))
            return f"Here are the first 5 generated queries:\n\n{sample}"
        if any(word in lower for word in ["download", "save", "export"]):
            return "Use the download button below to save all generated SQL queries into a TXT file."
        if any(word in lower for word in ["what can you do", "help", "how"]) :
            return "I can read your uploaded XLSX spec and generate 20 complex SQL queries for functional testing. Ask me to 'generate SQL queries' when you're ready."

    return "Ask me to generate SQL queries from the uploaded file, or say 'help' for how to use this agent."


def main() -> None:
    st.set_page_config(page_title="Functional Spec Chatbot", page_icon="💬")
    st.title("Functional Spec SQL Chatbot")
    st.write(
        "Upload an XLSX functional spec and chat with the agent to generate SQL queries for functional testing."
    )

    initialize_state()

    uploaded_file = st.file_uploader("Upload XLSX file", type=["xlsx"] )
    if uploaded_file is not None:
        st.session_state.uploaded_file = uploaded_file
        st.success("File uploaded. You can now ask me to generate SQL queries.")

    for message in st.session_state.messages:
        if message["role"] == "user":
            st.chat_message("user").write(message["content"])
        else:
            st.chat_message("assistant").write(message["content"])

    if st.session_state.uploaded_file:
        user_input = st.chat_input(placeholder="Ask me to generate SQL queries from the uploaded file...")
        if user_input:
            append_user_message(user_input)
            response = generate_agent_response(user_input)
            append_agent_message(response)
    else:
        st.info("Waiting for Excel upload before accepting chat questions.")

    if st.session_state.queries:
        st.markdown("### Generated SQL Queries")
        for idx, query in enumerate(st.session_state.queries, start=1):
            st.code(query, language="sql")

        download_text = "\n\n".join(f"-- Query {idx}\n{query}" for idx, query in enumerate(st.session_state.queries, start=1))
        st.download_button(
            label="Download SQL queries as TXT",
            data=download_text,
            file_name="generated_queries.txt",
            mime="text/plain",
        )

    if st.session_state.error:
        st.error(f"Last error: {st.session_state.error}")


if __name__ == "__main__":
    main()
