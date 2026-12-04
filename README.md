# Self-Healing Autonomous Text-to-SQL Agent

This project lets users ask natural-language questions about a PostgreSQL database. A LangGraph workflow inspects the live schema, generates a query with an LLM, validates that the query is read-only, executes it, and returns a predictable Pydantic response.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component diagram, request sequence, LangGraph state machine, and safety boundaries.

The distinguishing feature is bounded self-healing. When PostgreSQL rejects a query, the workflow sends the failed SQL and the database error back to the LLM. The model can repair the query up to two times; the workflow then returns a structured error instead of looping indefinitely.

## Workflow

```text
Question
   ↓
Inspect PostgreSQL tables, columns, and foreign keys
   ↓
Generate structured SQLGeneration JSON
   ↓
Validate single-statement read-only SQL
   ↓
Execute against PostgreSQL
   ├─ success → AgentResponse JSON
   └─ error → regenerate with failed SQL + PostgreSQL error (max 2 retries)
```

The read-only guard blocks writes, DDL, transaction control, `SELECT INTO`, and row-locking clauses. The PostgreSQL session also uses `default_transaction_read_only=on` as defense in depth. Parameters are not accepted from the model, and only a validated single statement reaches the database cursor.

## Setup

1. Create and activate a virtual environment.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill in the PostgreSQL and Groq values.

3. Start the Streamlit UI:

   ```powershell
   streamlit run app.py
   ```

   Or use the CLI:

   ```powershell
   python main.py
   ```

## Structured response

Every completed request is represented by `AgentResponse` in `contracts.py`:

```json
{
  "question": "How many customers are there?",
  "status": "success",
  "sql": "SELECT COUNT(*) FROM customer",
  "explanation": "Counts rows in customer.",
  "columns": ["count"],
  "rows": [{"count": 599}],
  "attempts": 1,
  "retries": 0,
  "error": null,
  "repair_history": []
}
```

## Project layout

- `agent_workflow.py` — LangGraph nodes, routing, retry budget, and execution.
- `schema_extractor.py` — live PostgreSQL schema and foreign-key discovery.
- `sql_guard.py` — read-only SQL validation.
- `contracts.py` — Pydantic generation and response contracts.
- `llm.py` — structured Groq request and repair prompt.
- `app.py` — Streamlit interface.
- `main.py` — terminal interface.

## Tests

Run the available unit tests after installing dependencies:

```powershell
python -m unittest discover -p "test_*.py"
```
