import unittest

import db


class SqlPlaceholderTests(unittest.TestCase):
    def test_replaces_only_real_placeholders(self):
        query = """SELECT ?, '?' AS single_quoted, "?" AS identifier -- ?
, ? /* ? */"""
        self.assertEqual(
            db._sql(query),
            """SELECT $1, '?' AS single_quoted, "?" AS identifier -- ?
, $2 /* ? */""",
        )

    def test_handles_escaped_quotes_and_nested_comments(self):
        query = "SELECT 'it''s ?' AS value, ? /* outer ? /* inner ? */ still ? */"
        self.assertEqual(
            db._sql(query),
            "SELECT 'it''s ?' AS value, $1 /* outer ? /* inner ? */ still ? */",
        )

    def test_handles_postgres_dollar_quoted_strings(self):
        query = "SELECT $$ ? $$, $body$ ? $body$, ?"
        self.assertEqual(db._sql(query), "SELECT $$ ? $$, $body$ ? $body$, $1")

    def test_numbers_placeholders_in_order(self):
        self.assertEqual(db._sql("SELECT ?, ?, ?"), "SELECT $1, $2, $3")

    def test_query_without_placeholders_is_unchanged(self):
        query = "SELECT 'question ?' -- ?\n/* ? */"
        self.assertEqual(db._sql(query), query)


if __name__ == "__main__":
    unittest.main()

