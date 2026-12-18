import unittest
from unittest.mock import AsyncMock, patch

import routers
import scheduler
import main


class StartupSmokeTests(unittest.TestCase):
    def test_all_runtime_modules_import_and_dispatcher_builds(self):
        dispatcher = routers.build_dispatcher()
        self.assertEqual(len(dispatcher.sub_routers), 4)

    def test_legacy_main_entrypoint_exports_bot_main(self):
        from bot import main as bot_main
        self.assertIs(main.main, bot_main)


class ScheduledPostTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_delivery_is_not_marked_done(self):
        post = {"id": 5, "chat_id": "@target", "from_chat": -1001, "message_id": 77}
        bot = AsyncMock()
        bot.copy_message.side_effect = RuntimeError("temporary Telegram error")
        with patch("scheduler.db.due_posts", new=AsyncMock(return_value=[post])), \
             patch("scheduler.db.post_done", new=AsyncMock()) as mark_done, \
             patch("scheduler.db.post_failed", new=AsyncMock()) as mark_failed:
            await scheduler.run_scheduled_posts(bot)
        mark_done.assert_not_awaited()
        mark_failed.assert_awaited_once()
        self.assertEqual(mark_failed.await_args.args[0], 5)

    async def test_successful_delivery_is_marked_done(self):
        post = {"id": 6, "chat_id": "@target", "from_chat": -1001, "message_id": 78}
        bot = AsyncMock()
        with patch("scheduler.db.due_posts", new=AsyncMock(return_value=[post])), \
             patch("scheduler.db.post_done", new=AsyncMock()) as mark_done:
            await scheduler.run_scheduled_posts(bot)
        bot.copy_message.assert_awaited_once_with("@target", -1001, 78)
        mark_done.assert_awaited_once_with(6)


if __name__ == "__main__":
    unittest.main()
