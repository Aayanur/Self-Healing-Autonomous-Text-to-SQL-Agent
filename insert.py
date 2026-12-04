"""Deprecated write utility.

The application is intentionally read-only.  This module remains as a clear
compatibility stub so an old command cannot accidentally create or mutate
databases after the project moved from MySQL to PostgreSQL.
"""


def create_massive_data():
    raise RuntimeError(
        "Data generation is disabled: this Text-to-SQL agent is PostgreSQL read-only."
    )


if __name__ == "__main__":
    create_massive_data()

