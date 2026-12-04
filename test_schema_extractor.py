import unittest
from schema_extractor import get_foreign_keys

class MockCursor:
    def __init__(self, rows):
        self._rows = rows
    def execute(self, sql, params=None):
        pass
    def fetchall(self):
        return self._rows

class TestSchemaExtractor(unittest.TestCase):
    def test_single_fk_per_table(self):
        rows = [("A", "b_id", "B", "id")]
        cursor = MockCursor(rows)
        fks = get_foreign_keys(cursor, "test_db")
        expected = {"A": {"B": [{"column": "b_id", "referenced_column": "id"}]}}
        self.assertEqual(fks, expected)

    def test_multi_fk_same_table(self):
        rows = [
            ("film", "language_id", "language", "language_id"),
            ("film", "original_language_id", "language", "language_id")
        ]
        cursor = MockCursor(rows)
        fks = get_foreign_keys(cursor, "test_db")
        expected = {
            "film": {
                "language": [
                    {"column": "language_id", "referenced_column": "language_id"},
                    {"column": "original_language_id", "referenced_column": "language_id"}
                ]
            }
        }
        self.assertEqual(fks, expected)

    def test_no_fks(self):
        cursor = MockCursor([])
        fks = get_foreign_keys(cursor, "test_db")
        self.assertEqual(fks, {})

    def test_multiple_tables_with_fks(self):
        rows = [
            ("A", "b_id", "B", "id"),
            ("C", "d_id", "D", "id")
        ]
        cursor = MockCursor(rows)
        fks = get_foreign_keys(cursor, "test_db")
        expected = {
            "A": {"B": [{"column": "b_id", "referenced_column": "id"}]},
            "C": {"D": [{"column": "d_id", "referenced_column": "id"}]}
        }
        self.assertEqual(fks, expected)

if __name__ == '__main__':
    unittest.main()
