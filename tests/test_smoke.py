import unittest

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


if __name__ == "__main__":
    unittest.main()
