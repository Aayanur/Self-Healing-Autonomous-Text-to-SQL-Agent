import unittest
from unittest.mock import patch

from executor import execute_with_repair
from llm import generate_sql
from sql_guard import SQLValidationError


class FakeCursor:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append(sql)
        if len(self.calls) == 1:
            raise RuntimeError("column missing_col does not exist")

    def fetchall(self):
        return [(1,)]


class AgentSafetyTests(unittest.TestCase):
    def test_repair_prompt_contains_database_error(self):
        schema = {"tables": {"users": [{"name": "id", "type": "integer"}]}, "relationships": {}}
        with patch("llm.call_llm", return_value='{"sql":"SELECT id FROM users"}') as mocked:
            result = generate_sql(
                "List users",
                schema,
                failed_query="SELECT missing_col FROM users",
                database_error="column missing_col does not exist",
            )
        prompt = mocked.call_args.args[0]
        self.assertEqual(result.sql, "SELECT id FROM users")
        self.assertIn("column missing_col does not exist", prompt)

    def test_callback_repair_is_bounded_and_read_only(self):
        cursor = FakeCursor()
        rows, final_sql, attempts = execute_with_repair(
            cursor,
            "SELECT missing_col FROM users",
            repair_callback=lambda failed_sql, error: "SELECT id FROM users",
        )
        self.assertEqual(rows, [(1,)])
        self.assertEqual(final_sql, "SELECT id FROM users")
        self.assertEqual(len(attempts), 1)
        self.assertEqual(len(cursor.calls), 2)

        with self.assertRaises(SQLValidationError):
            execute_with_repair(cursor, "DELETE FROM users")


if __name__ == "__main__":
    unittest.main()

