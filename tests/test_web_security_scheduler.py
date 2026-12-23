import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import db
import scheduler
import web


class Request(dict):
    def __init__(self, app, headers=None, query=None):
        super().__init__()
        self.app = app
        self.headers = headers or {}
        self.query = query or {}


class WebSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_catalog_requires_init_data_even_when_subscription_is_off(self):
        bot = SimpleNamespace()
        request = Request({"bot": bot}, headers={"X-Init-Data": ""})
        with patch.object(db, "get_setting", new=AsyncMock(return_value="0")):
            response = await web.api_movies(request)
        self.assertEqual(response.status, 401)

    async def test_banned_user_cannot_use_web_catalog(self):
        request = Request({"bot": SimpleNamespace()})
        with patch.object(web, "verify_init", return_value=123), \
             patch.object(db, "touch_user", new=AsyncMock(return_value={"is_banned": True})):
            response = await web.api_movies(request)
        self.assertEqual(response.status, 403)
        self.assertIn(b"banned", response.body)

    async def test_web_panel_requires_both_permissions(self):
        with patch.object(db, "get_admin", new=AsyncMock(return_value={"permissions": "stats"})):
            self.assertFalse(await db.web_panel_allowed(123))
        with patch.object(db, "get_admin", new=AsyncMock(return_value={"permissions": "stats,payments"})):
            self.assertTrue(await db.web_panel_allowed(123))


class ReminderTests(unittest.IsolatedAsyncioTestCase):
    async def test_distant_vip_is_not_reminded_due_to_premium_expiry(self):
        now = datetime.now(timezone.utc)
        row = {
            "user_id": 77,
            "tariff_until": now + timedelta(hours=12),
            "vip_until": now + timedelta(days=10),
            "tariff_reminded": None,
            "vip_reminded": None,
        }
        bot = SimpleNamespace(send_message=AsyncMock())
        with patch.object(db, "get_setting", new=AsyncMock(return_value="1")), \
             patch.object(db, "_all", new=AsyncMock(side_effect=[[row], []])), \
             patch.object(db, "_one", new=AsyncMock(side_effect=[{"user_id": 77}, None])), \
             patch.object(db, "_run", new=AsyncMock()):
            await scheduler.expire_and_remind(bot)
        bot.send_message.assert_awaited_once()
        self.assertIn("Premium", bot.send_message.await_args.args[1])


class ScheduledPostTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_is_notified_after_eight_failed_attempts(self):
        post = {"id": 9, "chat_id": "c1", "from_chat": 10, "message_id": 99}
        bot = SimpleNamespace(
            copy_message=AsyncMock(side_effect=RuntimeError("bad source")),
            send_message=AsyncMock(),
        )
        with patch.object(db, "due_posts", new=AsyncMock(return_value=[post])), \
             patch.object(db, "post_failed", new=AsyncMock(return_value={"attempts": 8})), \
             patch.object(scheduler, "OWNER_ID", 123):
            await scheduler.run_scheduled_posts(bot)
        bot.send_message.assert_awaited_once()
        self.assertEqual(bot.send_message.await_args.args[0], 123)
        self.assertIn("8 marta", bot.send_message.await_args.args[1])

    async def test_failed_post_is_backed_off_and_does_not_block_later_post(self):
        posts = [
            {"id": 1, "chat_id": "c1", "from_chat": 10, "message_id": 1},
            {"id": 2, "chat_id": "c2", "from_chat": 10, "message_id": 2},
        ]
        bot = SimpleNamespace(copy_message=AsyncMock(side_effect=[RuntimeError("bad source"), object()]))
        with patch.object(db, "due_posts", new=AsyncMock(return_value=posts)), \
             patch.object(db, "post_failed", new=AsyncMock(return_value=None)) as failed, \
             patch.object(db, "post_done", new=AsyncMock()) as done:
            await scheduler.run_scheduled_posts(bot)
        failed.assert_awaited_once()
        self.assertEqual(failed.await_args.args[0], 1)
        done.assert_awaited_once_with(2)
        self.assertEqual(bot.copy_message.await_count, 2)


if __name__ == "__main__":
    unittest.main()
