# Context folder

The agent writes normalized snapshots of parsed inputs here.

- `context_latest.json` — the most recent parsed view of DDL tables, metadata
  columns, and instruction rules used to build lineage.

These files are regenerated on every `build_lineage()` / `run()` call and are safe
to delete; they exist to make the agent's working memory inspectable.
