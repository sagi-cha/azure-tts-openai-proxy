import unittest
import app

class ProxyTests(unittest.TestCase):
    def setUp(self):
        app._cache.clear()
        app._cache_bytes = 0

    def test_output_formats(self):
        self.assertEqual(app.output_format(None), "audio-24khz-48kbitrate-mono-mp3")
        self.assertEqual(app.output_format("wav"), "riff-24khz-16bit-mono-pcm")

    def test_ssml_escapes_text(self):
        body = app.ssml("Tom & <Jerry>", "en-US-AvaNeural")
        self.assertIn("Tom &amp; &lt;Jerry&gt;", body)
        self.assertIn("name='en-US-AvaNeural'", body)

    def test_bearer_key(self):
        class H(dict):
            def get(self, k, d=""):
                return super().get(k, d)
        self.assertEqual(app.bearer_key(H(Authorization="Bearer abc")), "abc")

    def test_cache_hit_and_eviction(self):
        app.CACHE_MAX_ITEMS = 2
        app.CACHE_MAX_BYTES = 1024 * 1024
        k1 = app.cache_key("hello", "en-US-AvaNeural", "mp3")
        k2 = app.cache_key("world", "en-US-AvaNeural", "mp3")
        k3 = app.cache_key("again", "en-US-AvaNeural", "mp3")
        app.cache_put(k1, b"one", "audio/mpeg")
        app.cache_put(k2, b"two", "audio/mpeg")
        self.assertEqual(app.cache_get(k1), (b"one", "audio/mpeg"))
        app.cache_put(k3, b"three", "audio/mpeg")
        self.assertIsNone(app.cache_get(k2))
        self.assertEqual(app.cache_get(k1), (b"one", "audio/mpeg"))

    def test_cache_key_differs_by_voice_and_format(self):
        a = app.cache_key("hello", "en-US-AvaNeural", "audio-24khz-48kbitrate-mono-mp3")
        b = app.cache_key("hello", "en-US-ChristopherNeural", "audio-24khz-48kbitrate-mono-mp3")
        c = app.cache_key("hello", "en-US-AvaNeural", "riff-24khz-16bit-mono-pcm")
        self.assertNotEqual(a, b)
        self.assertNotEqual(a, c)

if __name__ == "__main__":
    unittest.main()
