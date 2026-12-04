import unittest

from semantic_response import clarification_questions, render_response


MODEL = {
    "entities": {
        "customer": {
            "dimensions": ["first_name", "last_name"],
            "measures": ["customer_id"],
        }
    }
}


class SemanticResponseTests(unittest.TestCase):
    def test_vague_request_returns_questions(self):
        questions = clarification_questions("show me", MODEL)
        self.assertEqual(len(questions), 3)

    def test_plural_schema_term_is_resolved(self):
        self.assertEqual(clarification_questions("show customers", MODEL), [])

    def test_resolved_response_has_required_sections(self):
        response = render_response(
            {"intent": "detail", "entity": "customer", "metrics": ["first_name"]},
            "SELECT customer.first_name FROM customer",
            MODEL,
        )
        self.assertEqual(
            set(response), {"intent_text", "assumptions", "sql", "explanation"}
        )
        self.assertEqual(response["assumptions"], ["None"])


if __name__ == "__main__":
    unittest.main()
