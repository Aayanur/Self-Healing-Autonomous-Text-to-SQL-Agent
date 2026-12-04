"""Safe SQL execution primitive used by integrations and tests.

The LangGraph agent owns the LLM repair loop.  This helper is intentionally
small and callback-driven so callers cannot accidentally execute a write query
while adding their own bounded repair strategy.
"""

import logging
from collections.abc import Callable

from sql_guard import validate_read_only

logger = logging.getLogger(__name__)


def execute_with_repair(
    cursor,
    sql,
    params=None,
    max_retries=2,
    repair_callback: Callable[[str, Exception], str] | None = None,
):
    """Execute a read-only query and optionally ask a caller for bounded repairs.

    ``repair_callback`` receives the failed SQL and the database exception.  A
    caller can use it to invoke an LLM, but this function never does so itself.
    The returned tuple is ``(rows, final_sql, attempts)`` for compatibility with
    the original project.
    """
    current = validate_read_only(sql)
    attempts = []
    for _ in range(max(0, int(max_retries)) + 1):
        try:
            cursor.execute(current, params or [])
            return cursor.fetchall(), current, attempts
        except Exception as error:
            connection = getattr(cursor, "connection", None)
            if connection is not None:
                try:
                    connection.rollback()
                except Exception:
                    logger.debug("Could not roll back failed query", exc_info=True)
            if repair_callback is None or len(attempts) >= max_retries:
                raise
            repaired = repair_callback(current, error)
            repaired = validate_read_only(repaired)
            if repaired == current:
                raise
            attempts.append((current, error, repaired))
            current = repaired
            params = None
    raise RuntimeError("Query repair limit reached.")


def execute(cursor, sql, params=None):
    """Execute one validated read-only query and return all rows."""
    validated = validate_read_only(sql)
    logger.debug("Executing validated SQL: %s", validated)
    cursor.execute(validated, params or [])
    return cursor.fetchall()
