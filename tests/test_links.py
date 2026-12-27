import io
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


class MainTests(unittest.TestCase):
    def fake_load(self):
        offers = {
            "alpha": {"source": "https://a.test/"},
            "beta": {"source": "https://b.test/"},
            "gamma": {"source": "https://c.test/"},
        }
        lists = {"extra": {"source": "https://d.test/"}}
        return offers, {}, lists, {}

    def test_names_limit_the_check(self):
        with patch("links.load_all", return_value=self.fake_load()):
            with patch("links.look", return_value=("ok", "200")) as look:
                with patch("sys.stdout", new=io.StringIO()) as out:
                    code = links.main(["alpha", "gamma"])
        self.assertEqual(code, 0)
        checked = [call.args[0] for call in look.call_args_list]
        self.assertEqual(sorted(checked), ["https://a.test/", "https://c.test/"])
        self.assertIn("2 links: 0 dead, 0 to open by hand.", out.getvalue())

    def test_no_names_checks_every_link(self):
        with patch("links.load_all", return_value=self.fake_load()):
            with patch("links.look", return_value=("ok", "200")) as look:
                with patch("sys.stdout", new=io.StringIO()) as out:
                    code = links.main([])
        self.assertEqual(code, 0)
        checked = [call.args[0] for call in look.call_args_list]
        self.assertEqual(
            sorted(checked),
            ["https://a.test/", "https://b.test/", "https://c.test/", "https://d.test/"],
        )
        self.assertIn("4 links: 0 dead, 0 to open by hand.", out.getvalue())

    def test_shared_offer_and_list_name_checks_both(self):
        offers = {"shared": {"source": "https://offer.test/"}}
        lists = {"shared": {"source": "https://list.test/"}}
        with patch("links.load_all", return_value=(offers, {}, lists, {})):
            with patch("links.look", return_value=("ok", "200")) as look:
                with patch("sys.stdout", new=io.StringIO()) as out:
                    code = links.main(["shared"])
        self.assertEqual(code, 0)
        checked = [call.args[0] for call in look.call_args_list]
        self.assertEqual(sorted(checked), ["https://list.test/", "https://offer.test/"])
        self.assertIn("2 links: 0 dead, 0 to open by hand.", out.getvalue())

    def test_unknown_name_exits_2(self):
        with patch("links.load_all", return_value=self.fake_load()):
            with patch("links.look") as look:
                with patch("sys.stderr", new=io.StringIO()) as err:
                    code = links.main(["alpha", "typo"])
        self.assertEqual(code, 2)
        look.assert_not_called()
        self.assertIn("typo", err.getvalue())
        self.assertIn("unknown", err.getvalue().lower())
