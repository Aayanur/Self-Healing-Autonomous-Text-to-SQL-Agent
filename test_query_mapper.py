import unittest

from query_mapper import SemanticQueryError, generate_sql


MODEL = {
    "entities": {
        "film": {
            "dimensions": ["title", "category", "phone", "postal_code"],
            "measures": ["film_id", "release_year"],
            "relationships": {},
            "col_meta": {
                "title": {"concept": "asset_name"},
                "category": {"concept": "category"},
                "phone": {"concept": "phone"},
                "postal_code": {"concept": "zip_code"},
                "film_id": {"concept": "primary_key"},
                "release_year": {"concept": "year_field"},
            },
        }
    }
}


class QueryMapperSafetyTests(unittest.TestCase):
    def test_explicit_limit_is_outermost_clause(self):
        sql, params = generate_sql(
            {"entity": "film", "metrics": ["title"], "_raw_query": "first 10 films"},
            MODEL,
        )
        self.assertEqual(sql, "SELECT film.title FROM film LIMIT 10")
        self.assertEqual(params, [])

    def test_restricted_columns_are_not_selected_or_filtered(self):
        sql, params = generate_sql(
            {
                "entity": "film",
                "metrics": ["title", "phone", "postal_code"],
                "filters": [{"field": "phone", "operator": "=", "value": "555"}],
            },
            MODEL,
        )
        self.assertEqual(sql, "SELECT film.title FROM film")
        self.assertEqual(params, [])
        self.assertNotIn("phone", sql)
        self.assertNotIn("postal", sql)

    def test_aggregation_uses_where_group_by_having_order_and_limit(self):
        sql, params = generate_sql(
            {
                "entity": "film",
                "metrics": ["count:film_id"],
                "dimensions": ["category"],
                "filters": [{"field": "release_year", "operator": ">", "value": 2000}],
                "having": [{"field": "film_id", "aggregation": "COUNT", "operator": ">", "value": 10}],
                "order_by": [{"field": "film_id", "direction": "DESC"}],
                "limit": 5,
            },
            MODEL,
        )
        self.assertEqual(
            sql,
            "SELECT film.category, COUNT(film.film_id) FROM film "
            "WHERE film.release_year > %s GROUP BY film.category "
            "HAVING COUNT(film.film_id) > %s ORDER BY COUNT(film.film_id) DESC LIMIT 5",
        )
        self.assertEqual(params, [2000, 10])

    def test_only_restricted_output_is_rejected(self):
        with self.assertRaises(SemanticQueryError):
            generate_sql({"entity": "film", "metrics": ["phone"]}, MODEL)

    def test_empty_selection_never_falls_back_to_select_star(self):
        with self.assertRaises(SemanticQueryError):
            generate_sql({"entity": "film"}, MODEL)

    def test_plain_multi_column_selection_is_not_treated_as_arithmetic(self):
        sql, params = generate_sql(
            {"entity": "film", "metrics": ["title", "category"]}, MODEL
        )
        self.assertEqual(sql, "SELECT film.title, film.category FROM film")
        self.assertEqual(params, [])


if __name__ == "__main__":
    unittest.main()
