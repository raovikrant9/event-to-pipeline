"""Tests for the pieces that must never silently change. Run: python -m unittest discover tests"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etp import config, gate, people  # noqa: E402
from etp.common import company_key, root_domain  # noqa: E402
from etp.extractors import csv_list, expocad, mapyourshow  # noqa: E402
from etp.extractors.detect import advertised_count, candidate_links  # noqa: E402
from etp.fit import meets  # noqa: E402
from stages.s10_exhibitors import INFRA, clean_name  # noqa: E402
from stages.s20_resolve import score  # noqa: E402


class Names(unittest.TestCase):
    def test_company_key(self):
        self.assertEqual(company_key("The Acme Co., Inc."), company_key("ACME"))
        self.assertEqual(company_key("Ironbridge Conveyor Inc"), company_key("Ironbridge Conveyor"))

    def test_root_domain(self):
        self.assertEqual(root_domain("https://www.shop.acme.com/x"), "acme.com")
        self.assertEqual(root_domain("jane@sales.acme.co.uk"), "acme.co.uk")
        self.assertIsNone(root_domain("not a domain"))

    def test_sponsor_labels_and_infrastructure(self):
        self.assertEqual(clean_name("Corvane Compressors - GOLD SPONSOR"), "Corvane Compressors")
        self.assertTrue(INFRA.search("Show Office"))
        self.assertTrue(INFRA.search("Main Presentation Stage"))
        self.assertFalse(INFRA.search("Stagecoach Hydraulics"))


class Resolve(unittest.TestCase):
    def test_exact_match_beats_partial(self):
        self.assertGreaterEqual(score("Summit Pumps", "https://www.summitpumps.com/", 0), 8)
        self.assertLess(score("Summit Pumps", "https://summithaircare.com/", 0), 8)

    def test_directories_never_win(self):
        self.assertEqual(score("Acme", "https://www.linkedin.com/company/acme", 0), -1)

    def test_acronym(self):
        self.assertGreater(score("Allied Fluid Technologies", "https://aft.com/", 0),
                           score("Allied Fluid Technologies", "https://randomsite.com/", 0))


class Extractors(unittest.TestCase):
    def _csv(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        f.write(text)
        f.close()
        return csv_list.load(f.name)

    def test_csv_with_header(self):
        rows = self._csv("Exhibitor Name,Booth,Website\nAcme,101,acme.test\n")
        self.assertEqual((rows[0]["company"], rows[0]["booth"], rows[0]["website"]), ("Acme", "101", "acme.test"))

    def test_csv_without_header_keeps_first_row(self):
        rows = self._csv("Acme,101\nBeta,102\n")
        self.assertEqual([r["company"] for r in rows], ["Acme", "Beta"])

    def test_csv_virtual_grid_header_dropped(self):
        rows = self._csv("slick-cell l0,slick-cell l1\nAcme,101\n")
        self.assertEqual([r["company"] for r in rows], ["Acme"])

    def test_expocad_merge_dedupes_and_flags_floor_only(self):
        recs = [{"exhibitorName": "Acme", "directoryInfo": {"booths": [{"boothNumber": "1"}]}},
                {"exhibitorName": "ACME", "directoryInfo": {"booths": [{"boothNumber": "2"}]}}]
        floor = expocad.floor_names({"booths": [
            {"displayName": "* * Beta Corp", "status": "2", "boothNumber": "9"},
            {"displayName": "Empty", "status": "0", "boothNumber": "10"}]})
        rows = expocad.merge(recs, floor)
        self.assertEqual(rows[0]["booth"], "1 2")
        self.assertEqual([(r["company"], r["source"]) for r in rows[1:]], [("Beta Corp", "floorplan_only")])

    def test_mapyourshow_data_island(self):
        html = ("<script>var x = {exhname: 'Acme Pumps'}; this.onlinecontactsdata = "
                '[{"fullname":"Pat Doe","fname":"Pat","lname":"Doe","title":"VP Sales [East]",'
                '"email":"pat@acme.test","linkedin":"https://linkedin.test/company/acme"}];</script>')
        rec = mapyourshow.parse_html(html)
        self.assertEqual(rec["company"], "Acme Pumps")
        self.assertEqual(rec["staff"][0]["title"], "VP Sales [East]")   # brackets inside strings survive
        self.assertEqual(rec["staff"][0]["linkedin_url"], "")            # company pages are dropped

    def test_detect_helpers(self):
        html = ('<a href="/why-exhibit">Why exhibit</a><a href="https://x.mapyourshow.com/8_0/">Exhibitors</a>'
                "<p>Over 450 exhibitors</p>")
        links = candidate_links(html, "https://show.test/")
        self.assertIn("mapyourshow", links[0][1])
        self.assertEqual(advertised_count(html), 450)


PEOPLE = {"exclude": [r"\bassistant\b"], "per_company_cap": 2, "personas": [
    {"name": "leader", "match": [r"(vp|director).*sales"]},
    {"name": "owner", "match": [r"\bowner\b"], "only_small": True}]}


class People(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(people.classify("Sr. Dir. of Sales", PEOPLE), ("leader", 0))
        self.assertIsNone(people.classify("Assistant to the VP Sales", PEOPLE))
        self.assertIsNone(people.classify("Owner", PEOPLE))
        self.assertEqual(people.classify("Owner", PEOPLE, small=True), ("owner", 1))

    def test_booth_staff_first_and_dedupe(self):
        cands = [{"name": "A", "title": "VP Sales"}, {"name": "B", "title": "Director of Sales", "from_booth": True},
                 {"name": "b", "title": "Director of Sales"}]
        self.assertEqual([p["name"] for p in people.select(cands, PEOPLE)], ["B", "A"])


class Gate(unittest.TestCase):
    def test_reasons(self):
        ok = {"name": "Pat Doe", "first_name": "Pat", "company": "Acme", "email": "pat@acme.test"}
        self.assertIsNone(gate.problem(ok, "high"))
        self.assertEqual(gate.problem(ok, "low"), "low-confidence website match")
        self.assertIsNone(gate.problem({**ok, "email_source": "portal"}, "low"))
        self.assertEqual(gate.problem({**ok, "email": "info@acme.test"}, "high"), "role mailbox")
        self.assertEqual(gate.problem({**ok, "name": "Acme Inc"}, "high"), "person name is the company name")

    def test_fit_threshold(self):
        self.assertTrue(meets("high", "medium"))
        self.assertFalse(meets("low", "medium"))


class Config(unittest.TestCase):
    def test_examples_valid(self):
        for f in (ROOT / "config" / "examples").glob("*.yaml"):
            with self.subTest(f=f.name):
                config.load(str(f))

    def test_catches_problems(self):
        errs = config.check({"slug": "Bad Slug", "source": {"type": "pdf"}})
        self.assertTrue(any("slug" in e for e in errs))
        self.assertTrue(any("source.type" in e for e in errs))
        self.assertTrue(any("icp.product" in e for e in errs))


class DemoEndToEnd(unittest.TestCase):
    def test_demo(self):
        out = subprocess.run([sys.executable, str(ROOT / "run.py"), "demo"], capture_output=True, text=True,
                             cwd=ROOT, env={**os.environ, "DEMO_MODE": "1"}, timeout=180)
        self.assertEqual(out.returncode, 0, out.stderr)
        for s in ("show-infrastructure booths dropped", "45 done: 1 corrected", "hold_gate 1", "hold_suppressed",
                  "DEMO DONE"):
            self.assertIn(s, out.stdout)


if __name__ == "__main__":
    unittest.main()
