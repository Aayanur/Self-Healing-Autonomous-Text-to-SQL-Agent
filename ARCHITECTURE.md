# Project Architecture

## System overview

This project is a controlled, self-healing Text-to-SQL application. A user
asks a question in natural language, the agent reads the live PostgreSQL
schema, generates one SQL query, validates it as read-only, executes it, and
returns a structured response. If PostgreSQL reports an error, the failed SQL
and error are sent back to the model for a bounded repair attempt.

```mermaid
flowchart TD
    U[User]
    UI[Streamlit UI\napp.py]
    CLI[Terminal UI\nmain.py]
    AGENT[TextToSQLAgent\nagent_workflow.py]
    GRAPH[LangGraph workflow]
    SCHEMA[Schema inspection\nschema_extractor.py]
    LLM[Groq LLM\nllm.py]
    CONTRACTS[Pydantic contracts\ncontracts.py]
    GUARD[Read-only SQL guard\nsql_guard.py]
    EXEC[SQL execution\npsycopg]
    DB[(PostgreSQL\nSakila database)]
    RESPONSE[AgentResponse\nJSON-shaped result]
    REPAIR{Error and\nretry_count < 2?}

    U --> UI
    U --> CLI
    UI --> AGENT
    CLI --> AGENT
    AGENT --> GRAPH
    GRAPH --> SCHEMA
    SCHEMA --> DB
    SCHEMA --> LLM
    LLM --> CONTRACTS
    CONTRACTS --> GUARD
    GUARD --> EXEC
    EXEC --> DB
    EXEC --> REPAIR
    REPAIR -- Yes: failed SQL + PostgreSQL error --> LLM
    REPAIR -- No: success or retry limit --> RESPONSE
    GRAPH --> RESPONSE
    RESPONSE --> UI
    RESPONSE --> CLI
```

## Request lifecycle

```mermaid
sequenceDiagram
    participant User
    participant UI as Streamlit/CLI
    participant Graph as LangGraph
    participant PG as PostgreSQL
    participant Model as Groq LLM

    User->>UI: Natural-language question
    UI->>Graph: TextToSQLAgent.run(question)
    Graph->>PG: Read tables, columns, and foreign keys
    PG-->>Graph: Live schema metadata
    Graph->>Model: Question + schema + relationships
    Model-->>Graph: SQLGeneration JSON
    Graph->>Graph: Validate one SELECT/WITH query
    Graph->>PG: Execute validated SQL
    alt Query succeeds
        PG-->>Graph: Rows and columns
        Graph-->>UI: AgentResponse(status=success)
    else Query fails
        PG-->>Graph: PostgreSQL error
        Graph->>Model: Failed SQL + error + schema
        Model-->>Graph: Repaired SQLGeneration JSON
        Graph->>Graph: Validate and retry, maximum 2 retries
        Graph-->>UI: Success or structured error response
    end
```

## Main components

| Component | Responsibility |
| --- | --- |
| `app.py` | Streamlit chat interface, database selection, result display, and repair history. |
| `main.py` | Optional terminal interface for the same agent. |
| `agent_workflow.py` | LangGraph state machine, node routing, retry budget, execution, and final response assembly. |
| `schema_extractor.py` | Reads PostgreSQL `information_schema` and `pg_catalog` to discover tables, columns, and foreign-key relationships dynamically. |
| `llm.py` | Sends the schema and user question to Groq and parses the model's JSON response. It also builds repair prompts after failures. |
| `contracts.py` | Pydantic models for generated SQL, repair attempts, and the stable `AgentResponse` contract. |
| `sql_guard.py` | Enforces a single read-only `SELECT` or `WITH` statement and blocks writes, DDL, transaction commands, locks, and `SELECT INTO`. |
| `db.py` | Creates PostgreSQL connections and lists available databases. |
| `executor.py` | Reusable validated execution helper for integrations and tests. |
| `import_sakila_postgres.py` | Converts the bundled MySQL Sakila dump into PostgreSQL tables, data, identities, and foreign keys. |
| `config.py` | Loads `.env` settings and enables PostgreSQL session-level read-only mode for the application. |

## LangGraph state machine

The graph carries an `AgentState` object through these nodes:

1. `inspect_schema` — reads the current database structure.
2. `generate_sql` — asks the LLM for structured PostgreSQL SQL.
3. `validate_sql` — checks that the query is safe and executable as read-only SQL.
4. `execute_sql` — runs the validated query and normalizes rows into dictionaries.
5. `finish` — creates the final Pydantic `AgentResponse`.

Generation, validation, and execution failures route back to `generate_sql`
with the previous query and error message. The retry counter is bounded at two
repairs, preventing an infinite loop.

## Safety boundaries

There are two independent protections around database writes:

1. `sql_guard.py` rejects write keywords, multiple statements, locking clauses,
   `SELECT INTO`, and malformed SQL before execution.
2. Application connections use PostgreSQL's
   `default_transaction_read_only=on`, so the database session itself rejects
   write operations even if a validation mistake occurs.

The Sakila importer intentionally removes that session option because importing
the database is a setup operation. It is separate from normal user query
execution.

## Data and configuration flow

```text
.env
  ├── PostgreSQL host, port, user, password, and database
  ├── Groq API key and model name
  └── loaded by config.py

config.py -> db.py -> psycopg connection -> PostgreSQL
                                      ├── information_schema / pg_catalog
                                      └── Sakila tables and rows

question + live schema -> llm.py -> SQLGeneration
SQLGeneration -> sql_guard.py -> PostgreSQL
PostgreSQL result/error -> AgentResponse -> Streamlit or CLI
```

## Operational limitations

- The application supports PostgreSQL and read-only analytical questions.
- The model is limited to schema information supplied at request time.
- At most two SQL repair retries are attempted.
- The model response must contain structured JSON with `sql`, `explanation`,
  and `confidence` fields.
- Database writes are performed only by the Sakila setup/import process, not by
  user questions.

