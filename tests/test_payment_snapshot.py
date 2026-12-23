import unittest
from unittest.mock import patch

import db


class FakeTransaction:
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return False


class FakeConnection:
    def __init__(self):
        self.queries = []

    def transaction(self):
        return FakeTransaction()

    async def execute(self, query, *args):
        self.queries.append((query, args))
        return "SELECT 1"

    async def fetchrow(self, query, *args):
        self.queries.append((query, args))
        if "SELECT id FROM payments" in query:
            return None
        if "SELECT title,days,kind FROM tariffs" in query:
            return {"title": "Premium 30", "days": 30, "kind": "premium"}
        return {"id": 42}


class FakePool:
    def __init__(self):
        self.connection = FakeConnection()

    def acquire(self):
        return self

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *args):
        return False


class PaymentSnapshotTests(unittest.IsolatedAsyncioTestCase):
    async def test_payment_returns_mapping_with_id_for_receipt_handler(self):
        with patch.object(db, "POOL", FakePool()):
            row = await db.payment(123, 7, None, 9000, "receipt-file")
        self.assertEqual(row["id"], 42)

    async def test_payment_uses_terms_captured_when_tariff_was_selected(self):
        pool = FakePool()
        snapshot = {"title": "Old Premium", "days": 30, "kind": "premium"}
        with patch.object(db, "POOL", pool):
            row = await db.payment(123, 7, None, 9000, "receipt-file", tariff_snapshot=snapshot)
        self.assertEqual(row["id"], 42)
        self.assertFalse(any("SELECT title,days,kind FROM tariffs" in q for q, _ in pool.connection.queries))
        insert = next(args for q, args in pool.connection.queries if "INSERT INTO payments" in q)
        self.assertEqual(insert[-4:-1], ("Old Premium", 30, "premium"))
        self.assertEqual(insert[-1], "tariff")


if __name__ == "__main__":
    unittest.main()
