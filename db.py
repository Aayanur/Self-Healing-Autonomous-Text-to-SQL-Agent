"""PostgreSQL connection helpers."""

from config import DB_CONFIG

try:
    import psycopg
except ImportError:  # Keep schema/model unit tests importable without drivers.
    psycopg = None


def get_connection(database=None):
    """Return a live PostgreSQL connection.

    ``database`` selects a database at runtime.  PostgreSQL always needs a
    database to connect to, so the configured maintenance database is used
    when no selection is supplied.
    """
    if psycopg is None:
        raise RuntimeError(
            "PostgreSQL support is not installed. Run: pip install -r requirements.txt"
        )
    cfg = {**DB_CONFIG}
    if database:
        cfg["dbname"] = database
    return psycopg.connect(**cfg)


def list_databases(cursor):
    """Return connectable PostgreSQL databases, excluding templates."""
    cursor.execute(
        """
        SELECT datname
        FROM pg_catalog.pg_database
        WHERE datallowconn = TRUE
          AND datistemplate = FALSE
        ORDER BY datname
        """
    )
    return [row[0] for row in cursor.fetchall()]
