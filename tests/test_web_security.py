import hashlib
import hmac
import json
import time
import unittest
from urllib.parse import urlencode
from unittest.mock import patch

import web


BOT_TOKEN = "123456789:TEST_TOKEN_FOR_UNIT_TESTS"


def make_init_data(auth_date=None, user_id=12345):
    values = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "AAE-test-query",
        "user": json.dumps({"id": user_id, "first_name": "Test"}, separators=(",", ":")),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(values.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class VerifyInitTests(unittest.TestCase):
    def setUp(self):
        self.token_patch = patch.object(web, "BOT_TOKEN", BOT_TOKEN)
        self.token_patch.start()

    def tearDown(self):
        self.token_patch.stop()

    def test_accepts_valid_recent_payload(self):
        self.assertEqual(web.verify_init(make_init_data()), 12345)

    def test_rejects_tampered_payload(self):
        payload = make_init_data().replace("first_name", "last_name")
        self.assertIsNone(web.verify_init(payload))

    def test_rejects_expired_payload(self):
        self.assertIsNone(web.verify_init(make_init_data(int(time.time()) - 7 * 3600)))

    def test_rejects_future_timestamp(self):
        self.assertIsNone(web.verify_init(make_init_data(int(time.time()) + 120)))

    def test_rejects_duplicate_keys(self):
        self.assertIsNone(web.verify_init(make_init_data() + "&auth_date=1"))

    def test_rejects_empty_payload(self):
        self.assertIsNone(web.verify_init(""))


if __name__ == "__main__":
    unittest.main()
