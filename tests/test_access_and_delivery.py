import unittest
from unittest.mock import AsyncMock, patch

import db
import user
from routers import required_admin_permission


class JoinRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_pending_join_requests_count(self):
        with patch.object(db, "_one", new=AsyncMock(return_value={"ok": 1})) as query:
            self.assertTrue(await db.has_join_request(123, "-100123"))
        self.assertIn("status='pending'", query.await_args.args[0])


class ContactAccessTests(unittest.IsolatedAsyncioTestCase):
    async def test_contact_only_movie_is_not_unlocked_by_premium_toggle(self):
        with patch.object(user.db, "is_admin", new=AsyncMock(return_value=False)):
            allowed, kind = await user.check_access(123, {"id": 9, "access_type": "contact"})
        self.assertFalse(allowed)
        self.assertEqual(kind, "contact")


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_partial_delivery_is_not_reported_as_success(self):
        movie = {"id": 7, "video_file_id": "main-video"}
        parts = [{"part_no": 1}, {"part_no": 2}]
        with patch.object(user.db, "parts", new=AsyncMock(return_value=parts)), \
             patch.object(user, "_send_one", new=AsyncMock(side_effect=[True, False, True])) as send, \
             patch.object(user.db, "record_view", new=AsyncMock()) as record:
            result = await user.deliver(AsyncMock(), 55, movie, False)
        self.assertFalse(result)
        self.assertEqual(send.await_count, 3)
        record.assert_not_awaited()

    async def test_all_parts_can_be_delivered_without_parent_video(self):
        movie = {"id": 8}
        parts = [{"part_no": 1}, {"part_no": 2}]
        with patch.object(user.db, "parts", new=AsyncMock(return_value=parts)), \
             patch.object(user, "_send_one", new=AsyncMock(return_value=True)), \
             patch.object(user.db, "record_view", new=AsyncMock()) as record:
            result = await user.deliver(AsyncMock(), 55, movie, False)
        self.assertTrue(result)
        record.assert_awaited_once_with(55, 8)


class AdminStatePermissionTests(unittest.TestCase):
    def test_movie_state_requires_movie_permission(self):
        self.assertEqual(required_admin_permission("MovieFlow:media"), "movies")

    def test_broadcast_state_requires_broadcast_permission(self):
        self.assertEqual(required_admin_permission("AdminInput:broadcast"), "broadcast")

    def test_post_state_permission_depends_on_step(self):
        self.assertEqual(required_admin_permission("PostFlow:content"), "broadcast")
        self.assertEqual(required_admin_permission("PostFlow:code"), "movies")

    def test_admin_creation_is_owner_only(self):
        self.assertEqual(required_admin_permission("AdminAdd:uid"), "owner")


if __name__ == "__main__":
    unittest.main()
