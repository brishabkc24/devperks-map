import csv
import datetime as dt
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build
import check

TODAY = dt.date(2026, 12, 26)
OFFER = """name: Sample
provider: Someone
category: ai
kind: free-plan
status: open
what: A thing
duration: 1 year
who: [students]
conditions: None worth naming
card: no
official_countries: [NO, NP]
source: https://example.com/free
last_checked: 2026-12-26
"""
REPORT = "works: yes\ndate: 2026-12-26\nnote: Approved in two days with a student card\n"


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        for folder in ("offers", "reports/sample", "data", "country-lists"):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(ROOT / "data" / "countries.json", self.root / "data")
        self.write("offers/sample.yml", OFFER)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")

    def load(self):
        return check.load_all(self.root, TODAY)

    def test_csv_keeps_quoted_fields_and_uses_the_current_state(self):
        offers, _, _, _ = self.load()
        offers["sample"].update(name='Café, "Pro"', who=["students", "teachers"],
                                ends="2026-12-25")
        rows = csv.reader(io.StringIO(build.offers_csv(offers, TODAY)))
        self.assertEqual(list(rows), [
            ["slug", "name", "provider", "category", "kind", "state", "what",
             "duration", "who", "card", "source", "last_checked"],
            ["sample", 'Café, "Pro"', "Someone", "ai", "free-plan", "closed", "A thing",
             "1 year", "students teachers", "no", "https://example.com/free", "2026-12-26"],
        ])

    def assert_problem(self, text):
        problems = self.load()[3]
        self.assertTrue(any(text in p for p in problems), problems)

    def test_duplicate_offer_names_both_files(self):
        first = OFFER.replace("Sample", "Starter Pack").replace("Someone", "Example Co")
        self.write("offers/sample.yml", first)
        self.write("offers/second.yml", first.replace("Starter Pack", "starter   PACK")
                   .replace("Example Co", "EXAMPLE  co"))
        problems = self.load()[3]
        self.assertEqual(len(problems), 1)
        self.assertIn("offers/sample.yml", problems[0])
        self.assertIn("offers/second.yml", problems[0])

    def test_offers_can_share_a_source_and_either_name_or_provider(self):
        self.write("offers/second.yml", OFFER.replace("Sample", "Other"))
        self.write("offers/third.yml", OFFER.replace("Someone", "Another"))
        self.assertEqual(self.load()[3], [])

    def test_good_files_pass(self):
        self.write("reports/sample/NO-some-one.yml", REPORT)
        offers, reports, _, problems = self.load()
        self.assertEqual(problems, [])
        self.assertEqual(offers["sample"]["official_countries"], ["NO", "NP"])
        self.assertEqual(offers["sample"]["card"], "no")
        self.assertEqual(reports["sample"][0]["country"], "NO")

    def test_bad_offers_are_named(self):
        for old, new, expected in (
            ("card: no", "card: maybe", "card: use one of"),
            ("card: no\n", "", "card: missing"),
            ("card: no", "card: no\ncard: yes", "is there twice"),
            ("card: no", "card: no\nprice: 3", "price: not a known field"),
            ("[NO, NP]", "[Nepal]", "unknown country code"),
            ("[students]", "students", "who: use a list"),
            ("https://", "http://", "source: use the full"),
            ("https://example.com/free", "javascript:alert(1)", "source: use the full"),
            ("2026-12-26", "2026-02-30", "not a real date"),
            ("2026-12-26", "2027-03-01", "in the future"),
            ("2026-12-26", "26/12/2026", "YYYY-MM-DD"),
            ("what: A thing", "what: a: b", "not valid YAML"),
            ("what: A thing", "what: [a]", "write some text"),
        ):
            with self.subTest(new=new):
                self.write("offers/sample.yml", OFFER.replace(old, new))
                self.assert_problem(expected)

    def test_bad_reports_are_named(self):
        for name, text, expected in (
            ("sample/XX-a.yml", REPORT, "unknown country code"),
            ("sample/np-a.yml", REPORT, "name the file like"),
            ("other/NP-a.yml", REPORT, "no offer called other"),
            ("sample/NP-a.yml", REPORT.replace("yes", "maybe"), "use yes or no"),
            ("sample/NP-a.yml", "works: yes\ndate: 2026-12-26\nnote: ok\n", "say what happened"),
        ):
            with self.subTest(name=name, text=text):
                self.write(f"reports/{name}", text)
                self.assert_problem(expected)
                (self.root / "reports" / name).unlink()

    def test_shared_country_list(self):
        self.write("offers/sample.yml", OFFER.replace("[NO, NP]", "sample-regions"))
        self.assert_problem("a name from country-lists/")
        shared = "name: Regions\nsource: https://example.com/a\nlast_checked: 2026-12-26\ncountries: [NO, NP]\n"
        self.write("country-lists/sample-regions.yml", shared)
        offers, _, lists, problems = self.load()
        self.assertEqual(problems, [])
        self.assertEqual(build.scope_of(offers["sample"], lists)[0], ["NO", "NP"])
        self.write("country-lists/sample-regions.yml", shared.replace("NP", "Nepal"))
        self.assert_problem("unknown country code Nepal")

    def test_offer_file_name(self):
        self.write("offers/Bad Name.yml", OFFER)
        self.assert_problem("small letters, digits and hyphens")

    def test_report_belongs_to_its_author(self):
        changed = ["reports/sample/NP-Alice.yml", "offers/sample.yml", "README.md"]
        self.assertEqual(check.check_author("alice", changed), [])
        self.assertEqual(len(check.check_author("bob", changed)), 1)


class BuildTest(unittest.TestCase):
    offer = {
        "name": "<b>A</b>", "provider": "P", "category": "ai", "kind": "trial", "status": "open", "what": "W",
        "duration": "1 year", "who": ["students"], "conditions": "C", "card": "no",
        "official_countries": "unknown", "source": "https://example.com/?a=1&b=\"2\"",
        "last_checked": "2026-12-26",
    }

    def test_text_is_escaped(self):
        reports = [{"country": "NP", "user": "a", "works": "yes", "date": "2026-12-26", "note": "<script>x</script>"}]
        offers = {"a": self.offer}
        html = build.render_index(offers, {"a": reports}, {}, {"NP": "Nepal"}, TODAY)
        html += build.offer_page("a", offers, reports, {}, {"NP": "Nepal"}, TODAY)
        self.assertIn("&lt;b&gt;A&lt;/b&gt;", html)
        self.assertNotIn("<script>x", html)
        self.assertNotIn('b="2"', html)
        self.assertIn("&lt;script&gt;x", html)

    def test_country_pages_sort_offers_by_what_the_company_says(self):
        lists = {"shared": {"countries": ["NP"]}}
        for official, excluded, expected in (
            ("all", [], "yes"), (["NP"], [], "yes"), ("shared", [], "yes"), (["US"], [], "no"),
            ("all", ["NP"], "no"), ("unknown", ["NP"], "no"), ("unknown", ["CU"], "unlisted"), ("unknown", [], "unknown"),
        ):
            with self.subTest(official=official, excluded=excluded):
                offer = {**self.offer, "official_countries": official, "excluded_countries": excluded}
                self.assertEqual(build.country_status(offer, "NP", lists), expected)

    def test_country_page_escapes_text_and_leaves_out_closed_offers(self):
        offers = {"a": {**self.offer, "official_countries": "all"},
                  "b": {**self.offer, "name": "Gone", "official_countries": "all", "status": "closed"}}
        reports = {"a": [{"country": c, "user": "u", "works": "yes", "date": "2026-12-26", "note": f"<i>{c}</i>"}
                         for c in ("NP", "IN")]}
        html, count = build.country_page("NP", offers, reports, {}, {"NP": "Nepal", "IN": "India"}, TODAY)
        self.assertEqual(count, 1)
        self.assertIn("&lt;b&gt;A&lt;/b&gt;", html)
        self.assertIn("&lt;i&gt;NP&lt;/i&gt;", html)
        self.assertNotIn("&lt;i&gt;IN", html)
        self.assertNotIn("Gone", html)

    def test_every_country_has_its_own_file(self):
        names = check.load_countries().values()
        files = {build.country_file(name) for name in names}
        self.assertEqual(len(files), len(names))
        self.assertTrue({"nepal.html", "cote-divoire.html"} <= files, files)
        self.assertFalse(files & {"index.html", ".html"})

    def test_offer_closes_after_its_last_day(self):
        offer = {**self.offer, "ends": "2026-12-26"}
        self.assertEqual(build.state_of(offer, TODAY), "open")
        self.assertEqual(build.state_of(offer, TODAY + dt.timedelta(days=1)), "closed")


if __name__ == "__main__":
    unittest.main()
