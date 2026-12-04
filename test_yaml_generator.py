import unittest
from yaml_generator import _infer_concept, generate_yaml

class TestYamlGenerator(unittest.TestCase):
    def test_exact_match(self):
        self.assertEqual(_infer_concept("salary", "decimal"), "money_amount")

    def test_postal_code_not_job_title(self):
        self.assertEqual(_infer_concept("postal_code", "varchar"), "zip_code")

    def test_manager_not_person_age(self):
        self.assertNotEqual(_infer_concept("manager", "varchar"), "person_age")

    def test_category_name_with_table_context(self):
        self.assertEqual(_infer_concept("name", "varchar", table_name="category"), "category")

    def test_payment_date_not_money(self):
        self.assertEqual(_infer_concept("payment_date", "datetime"), "date_field")

    def test_phone_exact(self):
        self.assertEqual(_infer_concept("phone", "varchar"), "phone")

    def test_email_exact(self):
        self.assertEqual(_infer_concept("email", "varchar"), "email")

    def test_country_name_with_table_context(self):
        self.assertEqual(_infer_concept("name", "varchar", table_name="country"), "country")

    def test_multi_fk_yaml_generation(self):
        schema = {
            "film": [
                {"name": "language_id", "type": "int"},
                {"name": "original_language_id", "type": "int"}
            ],
            "language": [
                {"name": "language_id", "type": "int"}
            ]
        }
        fks = {
            "film": {
                "language": [
                    {"column": "language_id", "referenced_column": "language_id"},
                    {"column": "original_language_id", "referenced_column": "language_id"}
                ]
            }
        }
        
        model = generate_yaml(schema, fks)
        film_rels = model["entities"]["film"]["relationships"]
        
        self.assertIn("language__language_id", film_rels)
        self.assertIn("language__original_language_id", film_rels)
        
        self.assertEqual(film_rels["language__language_id"]["column"], "language_id")
        self.assertEqual(film_rels["language__language_id"]["table"], "language")
        self.assertEqual(film_rels["language__original_language_id"]["column"], "original_language_id")
        self.assertEqual(film_rels["language__original_language_id"]["table"], "language")

if __name__ == '__main__':
    unittest.main()
