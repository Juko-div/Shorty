import unittest
from tools.engine.frames import FrameCache


class FrameCacheTests(unittest.TestCase):
    def test_eviction_in_bytes_and_recency(self):
        cache = FrameCache(6)
        cache.put(1, b"123")
        cache.put(2, b"45")
        self.assertEqual(cache.get(1), b"123")
        cache.put(3, b"678")
        self.assertIsNone(cache.get(2))
        self.assertEqual(cache.size, 6)
        cache.put(1, b"x")
        self.assertEqual(cache.size, 4)
        cache.put(1, b"1234567")
        self.assertIsNone(cache.get(1))
        self.assertEqual(cache.get(3), b"678")
        self.assertEqual(cache.size, 3)
