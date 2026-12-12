import unittest
import app

class ProxyTests(unittest.TestCase):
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

if __name__ == "__main__":
    unittest.main()
