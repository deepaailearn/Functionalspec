# Functional Spec SQL Generator

This project provides a simple custom agent for generating 20 complex SQL test queries from a functional-spec XLSX file.

## Features

- Upload an Excel file that describes fact and dimension tables.
- Extract table/column metadata through a flexible column-mapping logic.
- Generate 20 SQL queries for functional testing.
- Download the queries in a TXT file.

## Installation

1. Open a terminal in this workspace.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

## CLI Usage

```bash
python app.py spec.xlsx --output generated_queries.txt
```

## Streamlit App

```bash
streamlit run streamlit_app.py
```

Then upload your XLSX file and download the generated SQL queries.

## Chatbot App

```bash
streamlit run streamlit_chatbot.py
```

Use the chat interface to upload the XLSX file, ask the agent to generate SQL queries, preview the first results, and download the TXT output.
