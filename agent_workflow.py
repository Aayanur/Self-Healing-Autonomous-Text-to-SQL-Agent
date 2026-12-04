"""LangGraph self-healing Text-to-SQL workflow for PostgreSQL."""

from typing import Any, TypedDict

from contracts import AgentResponse, RepairAttempt
from llm import generate_sql
from schema_extractor import get_foreign_keys, get_schema
from sql_guard import SQLValidationError, validate_read_only

try:
    from langgraph.graph import END, START, StateGraph
except ImportError:  # Provide a focused setup error instead of failing at import.
    END = START = StateGraph = None


MAX_RETRIES = 2


class AgentState(TypedDict, total=False):
    question: str
    schema: dict[str, Any]
    query: str
    explanation: str
    error: str | None
    attempts: int
    retry_count: int
    columns: list[str]
    rows: list[dict[str, Any]]
    repair_history: list[RepairAttempt]
    response: AgentResponse


def _column_name(description_item: Any) -> str:
    if hasattr(description_item, "name"):
        return description_item.name
    if isinstance(description_item, (tuple, list)):
        return str(description_item[0])
    return str(description_item)


def _rows_as_dicts(cursor: Any, rows: list[Any]) -> tuple[list[str], list[dict[str, Any]]]:
    columns = [_column_name(item) for item in (cursor.description or [])]
    normalized = []
    for row in rows:
        if isinstance(row, dict):
            normalized.append(dict(row))
        else:
            normalized.append(dict(zip(columns, row)))
    return columns, normalized


class TextToSQLAgent:
    """Compile once, then run a fresh schema-aware graph for each question."""

    def __init__(self, connection: Any, database_name: str | None = None, max_retries: int = MAX_RETRIES):
        self.connection = connection
        self.database_name = database_name or "current database"
        self.max_retries = max(0, min(int(max_retries), MAX_RETRIES))
        self.last_schema: dict[str, Any] | None = None
        self._graph = self._build_graph()

    def _build_graph(self):
        if StateGraph is None:
            raise RuntimeError(
                "LangGraph is not installed. Run: pip install -r requirements.txt"
            )
        graph = StateGraph(AgentState)
        graph.add_node("inspect_schema", self._inspect_schema)
        graph.add_node("generate_sql", self._generate_sql)
        graph.add_node("validate_sql", self._validate_sql)
        graph.add_node("execute_sql", self._execute_sql)
        graph.add_node("finish", self._finish)

        graph.add_edge(START, "inspect_schema")
        graph.add_conditional_edges(
            "inspect_schema",
            self._route_after_schema,
            {"generate_sql": "generate_sql", "finish": "finish"},
        )
        graph.add_conditional_edges(
            "generate_sql",
            self._route_after_generation,
            {"validate_sql": "validate_sql", "retry": "generate_sql", "finish": "finish"},
        )
        graph.add_conditional_edges(
            "validate_sql",
            self._route_after_validation,
            {"execute_sql": "execute_sql", "retry": "generate_sql", "finish": "finish"},
        )
        graph.add_conditional_edges(
            "execute_sql",
            self._route_after_execution,
            {"retry": "generate_sql", "finish": "finish"},
        )
        graph.add_edge("finish", END)
        return graph.compile()

    def _inspect_schema(self, state: AgentState) -> dict[str, Any]:
        cursor = None
        try:
            cursor = self.connection.cursor()
            tables = get_schema(cursor)
            relationships = get_foreign_keys(cursor, self.database_name)
        except Exception as exc:
            return self._record_failure(state, f"Schema inspection error: {exc}")
        finally:
            if cursor is not None:
                cursor.close()
        schema = {"tables": tables, "relationships": relationships}
        self.last_schema = schema
        return {"schema": schema, "error": None}

    def _route_after_schema(self, state: AgentState) -> str:
        return "generate_sql" if state.get("schema") else "finish"

    def _record_failure(self, state: AgentState, message: str) -> dict[str, Any]:
        retry_count = state.get("retry_count", 0) + 1
        history = list(state.get("repair_history", []))
        history.append(
            RepairAttempt(
                attempt=state.get("attempts", 0),
                failed_sql=state.get("query", ""),
                error=message,
            )
        )
        return {"error": message, "retry_count": retry_count, "repair_history": history}

    def _generate_sql(self, state: AgentState) -> dict[str, Any]:
        attempts = state.get("attempts", 0) + 1
        try:
            generated = generate_sql(
                state["question"],
                state["schema"],
                failed_query=state.get("query"),
                database_error=state.get("error"),
            )
            return {
                "query": generated.sql,
                "explanation": generated.explanation,
                "attempts": attempts,
                "error": None,
            }
        except Exception as exc:
            return {"attempts": attempts, **self._record_failure(state, str(exc))}

    def _validate_sql(self, state: AgentState) -> dict[str, Any]:
        try:
            validated = validate_read_only(state["query"])
            return {"query": validated, "error": None}
        except SQLValidationError as exc:
            return self._record_failure(state, str(exc))

    def _execute_sql(self, state: AgentState) -> dict[str, Any]:
        cursor = self.connection.cursor()
        try:
            cursor.execute(state["query"])
            rows = cursor.fetchall()
            columns, normalized_rows = _rows_as_dicts(cursor, rows)
            return {"columns": columns, "rows": normalized_rows, "error": None}
        except Exception as exc:
            # psycopg marks a transaction as failed after a statement error.
            # Roll back before the next repair attempt can execute.
            try:
                self.connection.rollback()
            except Exception:
                pass
            return self._record_failure(state, f"PostgreSQL error: {exc}")
        finally:
            cursor.close()

    def _route_after_generation(self, state: AgentState) -> str:
        if state.get("error"):
            return "retry" if state.get("retry_count", 0) <= self.max_retries else "finish"
        if state.get("query"):
            return "validate_sql"
        return "finish"

    def _route_after_validation(self, state: AgentState) -> str:
        if not state.get("error"):
            return "execute_sql"
        return "retry" if state.get("retry_count", 0) <= self.max_retries else "finish"

    def _route_after_execution(self, state: AgentState) -> str:
        if not state.get("error"):
            return "finish"
        return "retry" if state.get("retry_count", 0) <= self.max_retries else "finish"

    def _finish(self, state: AgentState) -> dict[str, Any]:
        succeeded = not state.get("error") and bool(state.get("query"))
        response = AgentResponse(
            question=state["question"],
            status="success" if succeeded else "error",
            sql=state.get("query"),
            explanation=state.get("explanation", ""),
            columns=state.get("columns", []),
            rows=state.get("rows", []),
            attempts=state.get("attempts", 0),
            retries=state.get("retry_count", 0),
            error=state.get("error"),
            repair_history=state.get("repair_history", []),
        )
        return {"response": response}

    def run(self, question: str) -> AgentResponse:
        """Run schema inspection, generation, validation, execution and repair."""
        if not question or not question.strip():
            return AgentResponse(
                question=question or "",
                status="error",
                error="Please enter a natural-language question.",
            )
        initial: AgentState = {
            "question": question.strip(),
            "attempts": 0,
            "retry_count": 0,
            "repair_history": [],
        }
        result = self._graph.invoke(initial)
        return result["response"]

    def close(self) -> None:
        self.connection.close()


def run_agent(question: str, connection: Any, database_name: str | None = None) -> AgentResponse:
    """Convenience API for integrations that own the connection lifecycle."""
    return TextToSQLAgent(connection, database_name=database_name).run(question)
