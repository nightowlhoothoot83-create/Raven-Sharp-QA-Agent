"""Offline tests; no real provider or external requests."""
import unittest
from check_public_saas import Target, check, SameOriginRedirect, MAX_BYTES
from urllib.request import Request

class PublicSmokeTest(unittest.TestCase):
    def setUp(self):
        self.target = Target("Sample", "https://sample.example/", "Sample App")

    def reply(self, status=200, final="https://sample.example/", media="text/html", body=b"<title>Sample App</title>"):
        return lambda _: (status, final, media, body)

    def test_html_contract(self):
        self.assertEqual(check(self.target, self.reply())[0], "PASS-PUBLIC")

    def test_errors(self):
        for getter in (
            self.reply(status=404),
            self.reply(final="https://other.example/"),
            self.reply(media="application/json"),
            self.reply(body=b"<title>Challenge</title>"),
            self.reply(body=b"x" * (MAX_BYTES + 1)),
        ):
            self.assertEqual(check(self.target, getter)[0], "FAIL-PUBLIC")

    def test_json_gate(self):
        target = Target("Gate", self.target.url, fields=(("ok", True), ("autonomousPublish", False)))
        for payload, result in (
            (b'{"ok":true,"autonomousPublish":false}', "PASS-PUBLIC"),
            (b'{"ok":1,"autonomousPublish":false}', "FAIL-PUBLIC"),
            (b'{"ok":true}', "FAIL-PUBLIC"),
            (b'{"ok":true,"autonomousPublish":true}', "FAIL-PUBLIC"),
            (b'[]', "FAIL-PUBLIC"),
            (b'invalid', "FAIL-PUBLIC"),
        ):
            self.assertEqual(check(target, self.reply(media="application/json", body=payload))[0], result)

    def test_redirect_guard(self):
        request = Request("https://sample.example/")
        handler = SameOriginRedirect()
        for bad in ("https://outside.example/", "http://sample.example/", "https://sample.example:8443/", "https://user@sample.example/"):
            with self.assertRaises(ValueError):
                handler.redirect_request(request, None, 302, "Moved", {}, bad)
        self.assertEqual(handler.redirect_request(request, None, 302, "Moved", {}, "https://sample.example/app").get_method(), "GET")

if __name__ == "__main__":
    unittest.main()
