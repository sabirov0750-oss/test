import json
import unittest
from unittest.mock import patch

import db
from aiogram.fsm.storage.base import StorageKey
from pg_storage import PostgresStorage, _key


class FakeConnection:
    def __init__(self):
        self.rows = {}

    async def execute(self, query, *args):
        key = args[0]
        if query.startswith("INSERT INTO fsm_storage") and "SET state=EXCLUDED.state" in query:
            state = args[1]
            self.rows.setdefault(key, {"state": state, "data": {}})
            self.rows[key]["state"] = state
        elif query.startswith("INSERT INTO fsm_storage") and "SET data=EXCLUDED.data" in query:
            encoded = args[1]
            self.rows.setdefault(key, {"state": None, "data": {}})
            self.rows[key]["data"] = json.loads(encoded)
        elif query.startswith("UPDATE fsm_storage SET state"):
            self.rows[key]["state"] = args[1]
        elif query.startswith("UPDATE fsm_storage SET data"):
            if key in self.rows:
                self.rows[key]["data"] = {}
        elif query.startswith("DELETE FROM fsm_storage"):
            if key in self.rows and self.rows[key]["state"] is None:
                del self.rows[key]
        return "OK"

    async def fetchval(self, query, key):
        row = self.rows.get(key)
        if not row:
            return None
        return row["state"] if "SELECT state" in query else json.dumps(row["data"])


class FakePool:
    def __init__(self):
        self.conn = FakeConnection()

    def acquire(self):
        return self

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, *args):
        return False


class PostgresStorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_state_and_data_round_trip_and_clear_removes_empty_row(self):
        pool = FakePool()
        storage = PostgresStorage()
        key = StorageKey(bot_id=1, chat_id=2, user_id=3)
        with patch.object(db, "POOL", pool):
            await storage.set_state(key, "UserFlow:receipt")
            await storage.set_data(key, {"amount": 9000, "title": "Premium"})
            self.assertEqual(await storage.get_state(key), "UserFlow:receipt")
            self.assertEqual(await storage.get_data(key), {"amount": 9000, "title": "Premium"})
            await storage.set_state(key, None)
            await storage.set_data(key, {})
            self.assertEqual(await storage.get_state(key), None)
            self.assertEqual(await storage.get_data(key), {})
            self.assertNotIn(_key(key), pool.conn.rows)


if __name__ == "__main__":
    unittest.main()
