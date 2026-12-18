import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import admin
import channels


class ChannelAdminValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_bot_admin_status_is_accepted(self):
        bot = SimpleNamespace(
            me=AsyncMock(return_value=SimpleNamespace(id=99)),
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status="administrator")),
        )
        self.assertTrue(await channels.bot_is_admin(bot, "-100123"))

    async def test_regular_member_is_not_accepted_as_channel_admin(self):
        bot = SimpleNamespace(
            me=AsyncMock(return_value=SimpleNamespace(id=99)),
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status="member")),
        )
        self.assertFalse(await channels.bot_is_admin(bot, "-100123"))

    async def test_join_request_requires_invite_users_permission(self):
        bot = SimpleNamespace(
            me=AsyncMock(return_value=SimpleNamespace(id=99)),
            get_chat_member=AsyncMock(return_value=SimpleNamespace(status="administrator", can_invite_users=True)),
        )
        self.assertTrue(await channels.bot_can_manage_join_requests(bot, "-100123"))
        bot.get_chat_member.return_value = SimpleNamespace(status="administrator", can_invite_users=False)
        self.assertFalse(await channels.bot_can_manage_join_requests(bot, "-100123"))

    async def test_unreachable_channel_is_not_accepted(self):
        bot = SimpleNamespace(
            me=AsyncMock(return_value=SimpleNamespace(id=99)),
            get_chat_member=AsyncMock(side_effect=RuntimeError("not enough rights")),
        )
        self.assertFalse(await channels.bot_is_admin(bot, "-100123"))


class MultiUploadTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_finishes_multi_movie_upload(self):
        msg = SimpleNamespace(text="❌ Bekor qilish", answer=AsyncMock())
        state = SimpleNamespace(clear=AsyncMock())
        await admin.add_code(msg, state)
        state.clear.assert_awaited_once()
        msg.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
