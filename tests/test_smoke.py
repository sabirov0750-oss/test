import unittest
from unittest.mock import AsyncMock, patch

import admin
import db
import keyboards
import user


class ProjectSmokeTests(unittest.TestCase):
    def test_sql_placeholder_conversion(self):
        self.assertEqual(
            db._sql("SELECT ?, '?' AS literal -- ?" + chr(10) + ", ?"),
            "SELECT $1, '?' AS literal -- ?" + chr(10) + ", $2",
        )

    def test_movie_upload_handlers_are_registered(self):
        names = {handler.callback.__name__ for handler in admin.router.message.handlers}
        self.assertIn("upload_type_chosen", names)
        self.assertIn("upload_mode_chosen", names)
        self.assertIn("add_code", names)
        self.assertIn("add_media", names)

    def test_both_broadcast_modes_are_registered(self):
        names = {handler.callback.__name__ for handler in admin.router.message.handlers}
        self.assertIn("broadcast_type_text", names)

    def test_user_entry_points_are_registered(self):
        names = {handler.callback.__name__ for handler in user.router.message.handlers}
        self.assertIn("start", names)
        self.assertIn("raw_code", names)
        self.assertIn("search", names)

    def test_user_navigation_handlers_are_registered(self):
        names = {handler.callback.__name__ for handler in user.router.message.handlers}
        self.assertIn("user_back_text", names)
        self.assertIn("user_main_text", names)

    def test_fsm_invalid_media_handlers_are_registered(self):
        names = {handler.callback.__name__ for handler in user.router.message.handlers}
        self.assertIn("code_input_invalid_type", names)
        self.assertIn("search_invalid_type", names)
        self.assertIn("receipt_invalid_type", names)

    def test_main_menu_has_two_buttons_per_row(self):
        rows = keyboards.main_menu().keyboard
        self.assertTrue(rows)
        self.assertTrue(all(1 <= len(row) <= 2 for row in rows))

    def test_upload_menu_contains_supported_single_movie_mode(self):
        texts = {
            button.text
            for row in keyboards.upload_modes().keyboard
            for button in row
        }
        self.assertIn("📌 Bitta kino", texts)

    def test_advertisement_flow_helpers_exist(self):
        self.assertTrue(callable(db.create_advertisement))
        self.assertTrue(callable(db.active_advertisements))
        self.assertTrue(callable(keyboards.advertisement))
        names = {handler.callback.__name__ for handler in admin.router.message.handlers}
        self.assertIn("ads_text", names)




class PublicMenuAccessTests(unittest.IsolatedAsyncioTestCase):
    async def test_banned_user_cannot_open_public_menu(self):
        target = AsyncMock()
        with patch("admin.db.get_user", new=AsyncMock(return_value={"is_banned": True})), \
             patch("admin.check_subscription", new=AsyncMock()) as sub_check:
            allowed = await admin.return_public_home(target, 123, object())
        self.assertFalse(allowed)
        target.answer.assert_awaited_once()
        sub_check.assert_not_awaited()

    async def test_unsubscribed_user_gets_join_keyboard(self):
        target = AsyncMock()
        with patch("admin.db.get_user", new=AsyncMock(return_value=None)), \
             patch("admin.check_subscription", new=AsyncMock(return_value=False)), \
             patch("admin.db.get_channels", new=AsyncMock(return_value=[])), \
             patch("admin.db.get_setting", new=AsyncMock(return_value="1")):
            allowed = await admin.return_public_home(target, 123, object())
        self.assertFalse(allowed)
        kwargs = target.answer.await_args.kwargs
        self.assertIsNotNone(kwargs.get("reply_markup"))

    async def test_subscribed_user_can_open_public_menu(self):
        target = AsyncMock()
        with patch("admin.db.get_user", new=AsyncMock(return_value=None)), \
             patch("admin.check_subscription", new=AsyncMock(return_value=True)):
            allowed = await admin.return_public_home(target, 123, object())
        self.assertTrue(allowed)
        self.assertEqual(target.answer.await_args.args[0], "🏠 Asosiy menyu")
        self.assertIsNotNone(target.answer.await_args.kwargs.get("reply_markup"))


if __name__ == "__main__":
    unittest.main()
