import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import links

URL = "https://example.org/offer"


@patch("links.urllib.request.urlopen")
class LinkTests(unittest.TestCase):
    def test_page_opens(self, urlopen):
        urlopen.return_value.__enter__.return_value.status = 200
        self.assertEqual(links.look(URL), ("ok", "200"))

    def test_only_missing_or_gone_pages_are_dead(self, urlopen):
        for code, expected in [(404, "dead"), (410, "dead"), (403, "unsure"),
                               (429, "unsure"), (500, "unsure")]:
            with self.subTest(code=code):
                urlopen.side_effect = HTTPError(URL, code, "error", {}, None)
                self.assertEqual(links.look(URL), (expected, f"answered {code}"))

    def test_unknown_host(self, urlopen):
        urlopen.side_effect = URLError(socket.gaierror("unknown host"))
        self.assertEqual(links.look(URL), ("dead", "unknown host"))

    def test_timeout_is_inconclusive(self, urlopen):
        for error in (socket.timeout("timed out"), URLError(socket.timeout("timed out"))):
            with self.subTest(error=error):
                urlopen.side_effect = error
                self.assertEqual(links.look(URL), ("unsure", "timed out"))
