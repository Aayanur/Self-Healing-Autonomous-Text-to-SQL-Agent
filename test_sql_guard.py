import unittest

from sql_guard import SQLValidationError, validate_read_only


class SQLGuardTests(unittest.TestCase):
    def test_allows_select_and_with_select(self):
        for sql in (
            "SELECT 1",
            "WITH recent AS (SELECT 1 AS value) SELECT * FROM recent;",
            "SELECT * FROM users WHERE name = 'DROP TABLE users'",
        ):
            self.assertTrue(validate_read_only(sql))

    def test_rejects_write_and_locking_statements(self):
        statements = (
            "DROP TABLE users",
            "SELECT 1; DELETE FROM users",
            "UPDATE users SET name = 'x'",
            "SELECT * FROM users FOR UPDATE",
            "INSERT INTO users VALUES (1)",
        )
        for sql in statements:
            with self.subTest(sql=sql), self.assertRaises(SQLValidationError):
                validate_read_only(sql)


if __name__ == "__main__":
    unittest.main()

