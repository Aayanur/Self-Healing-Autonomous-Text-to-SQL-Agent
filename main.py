"""CLI entry point for the self-healing PostgreSQL Text-to-SQL agent."""

from agent_workflow import TextToSQLAgent
from db import get_connection, list_databases


def pick_database() -> str:
    connection = get_connection()
    cursor = connection.cursor()
    try:
        databases = list_databases(cursor)
    finally:
        cursor.close()
        connection.close()

    if not databases:
        raise RuntimeError("No connectable PostgreSQL databases were found.")
    print("\nAvailable PostgreSQL databases:")
    for index, database in enumerate(databases, 1):
        print(f"  [{index}] {database}")

    while True:
        choice = input("\nSelect database (number or name): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(databases):
            return databases[int(choice) - 1]
        if choice in databases:
            return choice
        print("Invalid choice; try again.")


def print_response(response):
    print(f"\nStatus: {response.status}")
    if response.sql:
        print("SQL:\n", response.sql)
    if response.explanation:
        print("Explanation:", response.explanation)
    if response.status == "success":
        print(f"Rows: {len(response.rows)}")
        for row in response.rows:
            print(" ", row)
    else:
        print("Error:", response.error)
    if response.repair_history:
        print(f"Repairs attempted: {response.retries}")
        for repair in response.repair_history:
            print(f"  Attempt {repair.attempt}: {repair.error}")


def main():
    database = pick_database()
    agent = TextToSQLAgent(get_connection(database), database_name=database)
    print("\nAsk a question, type 'switch' to change databases, or 'exit' to quit.")
    try:
        while True:
            question = input("\nAsk: ").strip()
            if not question:
                continue
            if question.lower() in {"exit", "quit"}:
                break
            if question.lower() == "switch":
                agent.close()
                database = pick_database()
                agent = TextToSQLAgent(get_connection(database), database_name=database)
                continue
            print_response(agent.run(question))
    finally:
        agent.close()


if __name__ == "__main__":
    main()

