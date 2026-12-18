import unittest
from unittest.mock import patch

import db


class FakeTransaction:
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return False


class FakeConnection:
    def __init__(self, payment_row):
        self.payment_row = payment_row
        self.executed = []

    def transaction(self):
        return FakeTransaction()

    async def fetchrow(self, query, *args):
        if "SELECT * FROM payments" in query:
            return self.payment_row
        raise AssertionError("Unexpected query: " + query)

    async def execute(self, query, *args):
        self.executed.append((query, args))
        return "UPDATE 1"


class FakePool:
    def __init__(self, row):
        self.conn = FakeConnection(row)

    def acquire(self):
        return self

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, *args):
        return False


class DeletedPaymentTargetTests(unittest.IsolatedAsyncioTestCase):
    async def test_deleted_variant_is_not_converted_into_full_movie_purchase(self):
        row = {
            "id": 10, "status": "pending", "payment_type": "variant",
            "tariff_id": None, "variant_id": None, "movie_id": 55,
            "user_id": 123, "tariff_days": None, "tariff_kind": None,
        }
        pool = FakePool(row)
        with patch.object(db, "POOL", pool):
            result = await db.approve_payment(10, 999)
        self.assertIsNone(result)
        self.assertEqual(pool.conn.executed, [])

    async def test_deleted_movie_payment_is_not_marked_approved(self):
        row = {
            "id": 11, "status": "pending", "payment_type": "movie",
            "tariff_id": None, "variant_id": None, "movie_id": None,
            "user_id": 123, "tariff_days": None, "tariff_kind": None,
        }
        pool = FakePool(row)
        with patch.object(db, "POOL", pool):
            result = await db.approve_payment(11, 999)
        self.assertIsNone(result)
        self.assertEqual(pool.conn.executed, [])


if __name__ == "__main__":
    unittest.main()
