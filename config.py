"""Environment-backed configuration for the PostgreSQL agent."""

import os

try:
    from dotenv import load_dotenv
except ImportError:  # Optional for importing the project without its full env.
    def load_dotenv():
        return False


load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-20b")

# Keep the DB_* names as fallbacks so existing .env files do not break, while
# making the PostgreSQL settings explicit and using psycopg's ``dbname`` key.
DB_CONFIG = {
    "host": os.getenv("PGHOST", os.getenv("DB_HOST", "localhost")),
    "port": int(os.getenv("PGPORT", os.getenv("DB_PORT", "5432"))),
    "user": os.getenv("PGUSER", os.getenv("DB_USER", "postgres")),
    "password": os.getenv("PGPASSWORD", os.getenv("DB_PASSWORD", "")),
    "dbname": os.getenv("PGDATABASE", os.getenv("DB_NAME", "postgres")),
    "connect_timeout": int(os.getenv("PGCONNECT_TIMEOUT", "10")),
    # Defense in depth: even if a validation bug ever slips through, the
    # session itself cannot commit a write.
    "options": "-c default_transaction_read_only=on",
}
