import unittest
from unittest.mock import patch

import web


class CoverCacheTests(unittest.TestCase):
    def setUp(self):
        web._cover_cache.clear()
        web._cover_cache_bytes = 0

    def tearDown(self):
        web._cover_cache.clear()
        web._cover_cache_bytes = 0

    def test_cache_evicts_oldest_until_under_byte_limit(self):
        with patch.object(web, "_COVER_CACHE_MAX_BYTES", 5):
            web._cache_cover("a", b"1234")
            web._cache_cover("b", b"5678")
            self.assertIsNone(web._cover_cached("a"))
            self.assertEqual(web._cover_cached("b"), b"5678")
            self.assertEqual(web._cover_cache_bytes, 4)

    def test_cache_hit_refreshes_lru_order(self):
        with patch.object(web, "_COVER_CACHE_MAX_BYTES", 4):
            web._cache_cover("a", b"aa")
            web._cache_cover("b", b"bb")
            self.assertEqual(web._cover_cached("a"), b"aa")
            web._cache_cover("c", b"cc")
            self.assertIsNone(web._cover_cached("b"))
            self.assertEqual(web._cover_cached("a"), b"aa")
            self.assertEqual(web._cover_cached("c"), b"cc")

    def test_oversized_cover_is_not_cached(self):
        with patch.object(web, "_COVER_CACHE_MAX_BYTES", 3):
            web._cache_cover("large", b"1234")
            self.assertIsNone(web._cover_cached("large"))
            self.assertEqual(web._cover_cache_bytes, 0)


if __name__ == "__main__":
    unittest.main()
