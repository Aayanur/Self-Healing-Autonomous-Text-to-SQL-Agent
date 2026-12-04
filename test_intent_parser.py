import unittest
from unittest.mock import patch
import json
from intent_parser import get_intent
from llm import LLMError

MOCK_MODEL = {
    "entities": {
        "customer": {
            "dimensions": ["first_name", "last_name"],
            "measures": ["customer_id"],
            "relationships": {},
            "col_meta": {
                "first_name": {"concept": "person_name", "aggregatable": False},
                "last_name": {"concept": "person_name", "aggregatable": False},
                "customer_id": {"concept": "primary_key", "aggregatable": False},
            },
        }
    }
}

class TestIntentParser(unittest.TestCase):
    @patch('intent_parser.call_llm')
    def test_llm_error_returns_none(self, mock_call_llm):
        mock_call_llm.side_effect = LLMError("service down")
        self.assertIsNone(get_intent("query", MOCK_MODEL))

    @patch('intent_parser.call_llm')
    def test_empty_llm_response_returns_none(self, mock_call_llm):
        mock_call_llm.return_value = ""
        self.assertIsNone(get_intent("query", MOCK_MODEL))

    @patch('intent_parser.call_llm')
    def test_none_llm_response_returns_none(self, mock_call_llm):
        mock_call_llm.return_value = None
        self.assertIsNone(get_intent("query", MOCK_MODEL))

    @patch('intent_parser.call_llm')
    def test_valid_json_response(self, mock_call_llm):
        valid_json = {
            "intent": "detail",
            "entity": "customer",
            "metrics": ["first_name", "last_name"],
            "dimensions": [],
            "filters": [],
            "having": [],
            "order_by": [],
            "limit": None
        }
        mock_call_llm.return_value = json.dumps(valid_json)
        result = get_intent("query", MOCK_MODEL)
        self.assertIsNotNone(result)
        self.assertEqual(result["entity"], "customer")

    @patch('intent_parser.call_llm')
    def test_markdown_wrapped_json(self, mock_call_llm):
        valid_json = {
            "intent": "detail",
            "entity": "customer",
            "metrics": ["first_name", "last_name"],
            "dimensions": [],
            "filters": [],
            "having": [],
            "order_by": [],
            "limit": None
        }
        mock_call_llm.return_value = f"```json\n{json.dumps(valid_json)}\n```"
        result = get_intent("query", MOCK_MODEL)
        self.assertIsNotNone(result)
        self.assertEqual(result["entity"], "customer")

    @patch('intent_parser.call_llm')
    def test_invalid_json_returns_none(self, mock_call_llm):
        mock_call_llm.return_value = "not json at all"
        self.assertIsNone(get_intent("query", MOCK_MODEL))

    @patch('intent_parser.apply_key_mappings')
    @patch('intent_parser.call_llm')
    def test_key_mapper_integration(self, mock_call_llm, mock_apply_key_mappings):
        mock_apply_key_mappings.return_value = ("normalized query", {"client": "customer"})
        mock_call_llm.return_value = '{"intent": "detail"}'
        
        get_intent("client query", MOCK_MODEL)
        mock_apply_key_mappings.assert_called_with("client query")

if __name__ == '__main__':
    unittest.main()
