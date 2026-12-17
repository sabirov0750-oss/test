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

    def test_user_menu_buttons_are_fsm_reset_buttons_in_admin_router(self):
        self.assertIn("⭐ Premium", admin.ADMIN_MENU_TEXTS)
        self.assertIn("ℹ️ Yordam", admin.ADMIN_MENU_TEXTS)
        self.assertIn("🏠 Asosiy menyu", admin.ADMIN_MENU_TEXTS)

    def test_both_broadcast_modes_are_registered(self):
        names = {handler.callback.__name__ for handler in admin.router.message.handlers}
        self.assertIn("broadcast_type_text", names)

    def test_user_entry_points_are_registered(self):
        names = {handler.callback.__name__ for handler in user.router.message.handlers}
        self.assertIn("start", names)
        self.assertIn("raw_code", names)
        self.assertIn("search", names)

    def test_search_pagination_callback_is_registered(self):
        names = {handler.callback.__name__ for handler in user.router.callback_query.handlers}
        self.assertIn("search_next", names)

    def test_movie_share_deep_link_payload_round_trip(self):
        code = "Kino-12 / O'Connor"
        payload = user.encode_movie_start_payload(code)
        self.assertIsNotNone(payload)
        self.assertLessEqual(len(payload), 64)
        self.assertEqual(user.decode_movie_start_payload(payload), code)

    def test_legacy_movie_start_payload_remains_supported(self):
        self.assertEqual(user.decode_movie_start_payload("KINO_2026-12"), "KINO_2026-12")

    def test_oversized_movie_code_is_not_linked(self):
        self.assertIsNone(user.encode_movie_start_payload("X" * 100))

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

    def test_telegram_public_post_link_parser(self):
        self.assertEqual(
            admin._parse_telegram_post_link("https://t.me/cinema_test/123"),
            {"username": "@cinema_test", "message_id": 123},
        )

    def test_telegram_private_post_link_parser(self):
        self.assertEqual(
            admin._parse_telegram_post_link("https://t.me/c/123456789/456?single"),
            {"chat_id": -100123456789, "message_id": 456},
        )

    def test_invalid_telegram_post_link_is_rejected(self):
        self.assertIsNone(admin._parse_telegram_post_link("https://example.com/cinema/123"))

    def test_advertisement_flow_helpers_exist(self):
        self.assertTrue(callable(db.create_advertisement))
        self.assertTrue(callable(db.active_advertisements))
        self.assertTrue(callable(keyboards.advertisement))
        names = {handler.callback.__name__ for handler in admin.router.message.handlers}
        self.assertIn("ads_text", names)




class MovieAdminPermissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_upload_fsm_stops_when_movie_permission_is_revoked(self):
        msg = AsyncMock()
        state = AsyncMock()
        with patch("admin.require_message", new=AsyncMock(return_value=False)):
            allowed = await admin.require_movie_flow(msg, state)
        self.assertFalse(allowed)
        state.clear.assert_awaited_once()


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



class MovieDeliveryTests(unittest.IsolatedAsyncioTestCase):

    async def test_movie_card_sends_description_separately_from_poster_caption(self):
        target = AsyncMock()
        movie = {
            "id": 9, "code": "A9", "title": "Long title",
            "cover_file_id": "poster-file", "description": "D" * 1200,
        }
        with patch("user.db.get_setting", new=AsyncMock(return_value="0")):
            await user.card(target, movie)
        caption = target.answer_photo.await_args.kwargs["caption"]
        self.assertLess(len(caption), 1024)
        self.assertNotIn("Tavsif:", caption)
        target.answer.assert_awaited_once()
        self.assertTrue(target.answer.await_args.args[0].startswith("📄 <b>Tavsif:</b>"))
    async def test_search_query_is_parameterized_and_paginated(self):
        fake_rows = [{"id": 1, "code": "A1", "title": "Film"}]
        with patch("db._all", new=AsyncMock(return_value=fake_rows)) as query:
            rows = await db.search_movies("O'Connor", limit=7, offset=21)
        self.assertEqual(rows, fake_rows)
        sql, params = query.await_args.args
        self.assertIn("ILIKE ?", sql)
        self.assertEqual(params, ("%O'Connor%", "%O'Connor%", 7, 21))

    async def test_source_post_part_keeps_part_number_caption(self):
        bot = AsyncMock()
        ok = await user._deliver_record(
            bot, 123, {"source_chat_id": -100123, "source_message_id": 55},
            protect=True, part_no=2
        )
        self.assertTrue(ok)
        kwargs = bot.copy_message.await_args.kwargs
        self.assertEqual(kwargs["caption"], "2-qism")
        self.assertTrue(kwargs["protect_content"])

    async def test_invalid_file_id_falls_back_to_source_post(self):
        bot = AsyncMock()
        bot.send_video.side_effect = RuntimeError("invalid file id")
        ok = await user._deliver_record(
            bot, 123,
            {"video_file_id": "broken-id", "media_type": "video",
             "source_chat_id": -100123, "source_message_id": 55},
            protect=False,
        )
        self.assertTrue(ok)
        bot.send_video.assert_awaited_once()
        bot.copy_message.assert_awaited_once()

class MovieAdminManagementTests(unittest.IsolatedAsyncioTestCase):
    async def test_movie_admin_list_shows_ten_items_and_next_page(self):
        rows = [
            {"id": i, "code": f"K{i}", "title": f"Film {i}", "views_count": 0,
             "access_type": "free", "price": 0, "is_paid": False}
            for i in range(1, 12)
        ]
        target = AsyncMock()
        with patch("admin.db.movie_list", new=AsyncMock(return_value=rows)) as movie_list:
            await admin.send_movie_admin_list(target, 0)
        movie_list.assert_awaited_once_with(11, 0)
        self.assertEqual(target.answer.await_count, 11)
        nav_markup = target.answer.await_args_list[-1].kwargs["reply_markup"]
        self.assertEqual(
            nav_markup.inline_keyboard[0][0].callback_data,
            "movie:list:10",
        )

    async def test_movie_delete_menu_does_not_delete_before_confirmation(self):
        call = AsyncMock()
        call.data = "movie:delete:17"
        call.from_user.id = 42
        movie = {"id": 17, "title": "Test Movie", "code": "T17"}
        with patch("admin.require_call", new=AsyncMock(return_value=True)), \
             patch("admin.db.movie_id", new=AsyncMock(return_value=movie)), \
             patch("admin.db.delete_movie", new=AsyncMock()) as delete_movie:
            await admin.movie_delete_confirm_menu(call)
        delete_movie.assert_not_awaited()
        markup = call.message.answer.await_args.kwargs["reply_markup"]
        self.assertEqual(
            markup.inline_keyboard[0][0].callback_data,
            "movie:deleteconfirm:17",
        )

    async def test_movie_delete_only_runs_after_confirmation(self):
        call = AsyncMock()
        call.data = "movie:deleteconfirm:17"
        call.from_user.id = 42
        movie = {"id": 17, "title": "Test Movie", "code": "T17"}
        with patch("admin.require_call", new=AsyncMock(return_value=True)), \
             patch("admin.db.movie_id", new=AsyncMock(return_value=movie)), \
             patch("admin.db.delete_movie", new=AsyncMock()) as delete_movie:
            await admin.movie_delete_confirm(call)
        delete_movie.assert_awaited_once_with(17)
        call.message.edit_text.assert_awaited_once()

    async def test_movie_delete_cancel_does_not_delete(self):
        call = AsyncMock()
        call.data = "movie:deletecancel:17"
        call.from_user.id = 42
        with patch("admin.require_call", new=AsyncMock(return_value=True)), \
             patch("admin.db.delete_movie", new=AsyncMock()) as delete_movie:
            await admin.movie_delete_cancel(call)
        delete_movie.assert_not_awaited()
        call.message.edit_text.assert_awaited_once()

    def test_movie_management_callbacks_are_registered(self):
        names = {handler.callback.__name__ for handler in admin.router.callback_query.handlers}
        self.assertIn("movie_list_page", names)
        self.assertIn("movie_edit_menu", names)
        self.assertIn("movie_edit_field", names)
        self.assertIn("movie_delete_confirm_menu", names)
        self.assertIn("movie_delete_confirm", names)
        self.assertIn("movie_delete_cancel", names)



class MoviePartAdminTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_part_confirmation_does_not_mislabel_its_number(self):
        msg = AsyncMock()
        msg.text = None
        msg.from_user.id = 42
        state = AsyncMock()
        state.get_data = AsyncMock(return_value={
            "action": "part_media",
            "movie_id": 23,
        })
        with patch("admin.require_message", new=AsyncMock(return_value=True)), \
             patch("admin._resolve_movie_source", new=AsyncMock(
                 return_value=("video-file", "video", None, None)
             )), \
             patch("admin.db.add_part", new=AsyncMock()) as add_part:
            await admin.admin_input(msg, state, object())
        add_part.assert_awaited_once_with(23, "video-file", None, None, "video")
        self.assertEqual(
            msg.answer.await_args.args[0],
            "✅ Qo‘shimcha qism saqlandi.",
        )
        state.clear.assert_awaited_once()

    async def test_part_upload_database_error_is_reported_without_crashing(self):
        msg = AsyncMock()
        msg.text = None
        msg.from_user.id = 42
        state = AsyncMock()
        state.get_data = AsyncMock(return_value={
            "action": "part_media",
            "movie_id": 23,
        })
        with patch("admin.require_message", new=AsyncMock(return_value=True)), \
             patch("admin._resolve_movie_source", new=AsyncMock(
                 return_value=("video-file", "video", None, None)
             )), \
             patch("admin.db.add_part", new=AsyncMock(
                 side_effect=RuntimeError("database unavailable")
             )):
            await admin.admin_input(msg, state, object())
        self.assertIn("Qism saqlanmadi", msg.answer.await_args.args[0])
        state.clear.assert_not_awaited()


class MoviePlaybackTests(unittest.IsolatedAsyncioTestCase):
    async def _play(self, movie, parts):
        call = AsyncMock()
        call.data = "watch:23"
        call.from_user.id = 123
        delivery = AsyncMock(return_value=True)
        with patch("user.gate_call", new=AsyncMock(return_value=True)), \
             patch("user.db.movie_id", new=AsyncMock(return_value=movie)), \
             patch("user.is_admin_user", new=AsyncMock(return_value=True)), \
             patch("user.db.parts", new=AsyncMock(return_value=parts)), \
             patch("user._deliver_record", new=delivery), \
             patch("user.db.record_view", new=AsyncMock()):
            await user.watch(call, AsyncMock())
        return delivery.await_args_list

    @staticmethod
    def delivered_part_numbers(calls):
        numbers = []
        for item in calls:
            if "part_no" in item.kwargs:
                numbers.append(item.kwargs["part_no"])
            elif len(item.args) > 4:
                numbers.append(item.args[4])
            else:
                numbers.append(None)
        return numbers

    async def test_main_video_and_added_parts_are_numbered_from_one(self):
        movie = {
            "id": 23, "access_type": "free", "is_paid": False,
            "video_file_id": "main-video",
        }
        parts = [
            {"part_no": 1, "video_file_id": "part-1"},
            {"part_no": 2, "video_file_id": "part-2"},
        ]
        calls = await self._play(movie, parts)
        self.assertEqual(self.delivered_part_numbers(calls), [1, 2, 3])

    async def test_parts_without_main_video_start_from_one(self):
        movie = {
            "id": 23, "access_type": "free", "is_paid": False,
            "video_file_id": None, "source_chat_id": None,
            "source_message_id": None,
        }
        parts = [
            {"part_no": 1, "video_file_id": "part-1"},
            {"part_no": 2, "video_file_id": "part-2"},
        ]
        calls = await self._play(movie, parts)
        self.assertEqual(self.delivered_part_numbers(calls), [1, 2])


    async def test_partial_delivery_reports_when_main_video_fails(self):
        call = AsyncMock()
        call.data = "watch:23"
        call.from_user.id = 123
        movie = {
            "id": 23, "access_type": "free", "is_paid": False,
            "video_file_id": "main-video",
        }
        delivery = AsyncMock(side_effect=[False, True])
        parts = [{"part_no": 1, "video_file_id": "part-1"}]
        with patch("user.gate_call", new=AsyncMock(return_value=True)), \
             patch("user.db.movie_id", new=AsyncMock(return_value=movie)), \
             patch("user.is_admin_user", new=AsyncMock(return_value=True)), \
             patch("user.db.parts", new=AsyncMock(return_value=parts)), \
             patch("user._deliver_record", new=delivery), \
             patch("user.db.record_view", new=AsyncMock()):
            await user.watch(call, AsyncMock())
        warnings = [
            item.args[0]
            for item in call.message.answer.await_args_list
        ]
        self.assertTrue(any("asosiy video" in item for item in warnings))


class MovieCodeLookupTests(unittest.IsolatedAsyncioTestCase):
    def test_normalized_movie_code_index_is_in_database_schema(self):
        self.assertIn(
            "CREATE INDEX IF NOT EXISTS idx_movies_code_normalized",
            db.SCHEMA,
        )

    async def test_movie_code_lookup_trims_and_ignores_letter_case(self):
        movie = {"id": 17, "code": "KINO-Ab12", "title": "Test"}
        with patch("db._one", new=AsyncMock(return_value=movie)) as query:
            result = await db.get_movie("  kino-aB12  ")
        self.assertEqual(result, movie)
        sql, params = query.await_args.args
        self.assertIn("UPPER(BTRIM(code)) = UPPER(?)", sql)
        self.assertEqual(params, ("kino-aB12",))

    async def test_empty_or_oversized_movie_codes_do_not_query_database(self):
        with patch("db._one", new=AsyncMock()) as query:
            self.assertIsNone(await db.get_movie("   "))
            self.assertIsNone(await db.get_movie("X" * 65))
        query.assert_not_awaited()


    async def test_idle_user_can_send_alphanumeric_movie_code_directly(self):
        msg = AsyncMock()
        msg.text = "  Kino-Ab12  "
        with patch("user.gate", new=AsyncMock(return_value=True)), \
             patch("user.show_code", new=AsyncMock()) as show_code:
            await user.raw_code(msg, object())
        show_code.assert_awaited_once_with(msg, "Kino-Ab12")

    async def test_idle_user_code_length_is_limited(self):
        msg = AsyncMock()
        msg.text = "X" * 65
        with patch("user.gate", new=AsyncMock(return_value=True)) as gate, \
             patch("user.show_code", new=AsyncMock()) as show_code:
            await user.raw_code(msg, object())
        gate.assert_not_awaited()
        show_code.assert_not_awaited()
        self.assertIn("64", msg.answer.await_args.args[0])


class UserMenuNavigationTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def assert_back_keyboard(test_case, markup):
        labels = {
            button.text
            for row in markup.keyboard
            for button in row
        }
        test_case.assertIn("⬅️ Orqaga", labels)
        test_case.assertIn("🏠 Asosiy menyu", labels)

    async def test_empty_newest_list_shows_navigation(self):
        msg = AsyncMock()
        msg.from_user.id = 123
        with patch("user.gate", new=AsyncMock(return_value=True)), \
             patch("user.db.new_movies", new=AsyncMock(return_value=[])):
            await user.newest(msg, AsyncMock(), object())
        self.assert_back_keyboard(self, msg.answer.await_args.kwargs["reply_markup"])

    async def test_empty_top_list_shows_navigation(self):
        msg = AsyncMock()
        msg.from_user.id = 123
        with patch("user.gate", new=AsyncMock(return_value=True)), \
             patch("user.db.top_movies", new=AsyncMock(return_value=[])):
            await user.top(msg, AsyncMock(), object())
        self.assert_back_keyboard(self, msg.answer.await_args.kwargs["reply_markup"])

    async def test_empty_premium_tariffs_shows_navigation(self):
        msg = AsyncMock()
        msg.from_user.id = 123
        with patch("user.gate", new=AsyncMock(return_value=True)), \
             patch("user.db.tariffs", new=AsyncMock(return_value=[])):
            await user.premium(msg, AsyncMock(), object())
        self.assert_back_keyboard(self, msg.answer.await_args.kwargs["reply_markup"])

    async def test_premium_tariff_list_keeps_reply_navigation_visible(self):
        msg = AsyncMock()
        msg.from_user.id = 123
        tariffs = [{
            "id": 5, "title": "30 kun", "days": 30,
            "price": 15000, "kind": "premium",
        }]
        with patch("user.gate", new=AsyncMock(return_value=True)), \
             patch("user.db.tariffs", new=AsyncMock(return_value=tariffs)):
            await user.premium(msg, AsyncMock(), object())
        self.assertEqual(msg.answer.await_count, 2)
        self.assert_back_keyboard(
            self, msg.answer.await_args_list[0].kwargs["reply_markup"]
        )
        inline_markup = msg.answer.await_args_list[1].kwargs["reply_markup"]
        self.assertEqual(
            inline_markup.inline_keyboard[0][0].callback_data,
            "tariff:5",
        )

    async def test_search_with_no_results_shows_navigation(self):
        msg = AsyncMock()
        msg.text = "Unknown film"
        with patch("user.gate", new=AsyncMock(return_value=True)), \
             patch("user.db.search_movies", new=AsyncMock(return_value=[])), \
             patch("user.db.get_setting", new=AsyncMock(return_value="Kino topilmadi")):
            await user.search(msg, AsyncMock(), object())
        self.assert_back_keyboard(self, msg.answer.await_args.kwargs["reply_markup"])


if __name__ == "__main__":
    unittest.main()
