import unittest
from unittest.mock import patch

import db


class FakeTransaction:
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return False


class FakeConnection:
    def transaction(self):
        return FakeTransaction()

    async def fetchrow(self, query, *args):
        if "SELECT title,days,kind FROM tariffs" in query:
            return {"title": "Premium 30", "days": 30, "kind": "premium"}
        return {"id": 42}


class FakePool:
    def acquire(self):
        return self

    async def __aenter__(self):
        return FakeConnection()

    async def __aexit__(self, *args):
        return False


class PaymentSnapshotTests(unittest.IsolatedAsyncioTestCase):
    async def test_payment_returns_mapping_with_id_for_receipt_handler(self):
        with patch.object(db, "POOL", FakePool()):
            row = await db.payment(123, 7, None, 9000, "receipt-file")
        self.assertEqual(row["id"], 42)


if __name__ == "__main__":
    unittest.main()
