"""Tests for the pieces that must never silently change. Run: python -m unittest discover tests"""
from __future__ import annotations

import copy
import datetime as dt
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from etp import attendance, config, docket, gate, people  # noqa: E402
from etp.common import company_key, root_domain  # noqa: E402
from etp.extractors import csv_list, expocad, mapyourshow  # noqa: E402
from etp.extractors.detect import advertised_count, candidate_links  # noqa: E402
from etp.fit import meets  # noqa: E402
from etp.providers import (apollo, databases, hunter, linkedin_posts, outflo, pdl, people_csv,  # noqa: E402
                           smartlead)
from stages.s10_exhibitors import INFRA, clean_name  # noqa: E402
from stages.s20_resolve import score  # noqa: E402
from stages import s60_contacts as s60, s96_outflo_push as s96, s98_docket as s98  # noqa: E402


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


class Databases(unittest.TestCase):
    def _cfg(self, text):
        f = Path(tempfile.mkdtemp()) / "event.yaml"
        f.write_text(text)
        return f

    def test_never_guesses(self):
        with mock.patch.dict(os.environ, {"DEMO_MODE": "", "PROSPEO_API_KEY": "x"}):
            with self.assertRaises(SystemExit) as e:
                databases.get({})
        self.assertIn("Which contact database", str(e.exception))

    def test_all_have_the_interface(self):
        for name in databases.DATABASES:
            mod = people_csv.PeopleCSV if name == "csv" else importlib.import_module(f"etp.providers.{name}")
            for attr in ("roster", "reveal_by_id", "reveal_by_name", "LABEL", "KEY", "PAGE_SIZE", "ROSTER_COST",
                         "COST_NOTE"):
                self.assertTrue(hasattr(mod, attr), f"{name}.{attr}")

    def test_write_keeps_comments_and_other_sections(self):
        for src in ("enrichment:\n  database:\n\n# about people\npeople:\n  x: 1   # note\n", "people:\n  x: 1   # note\n"):
            f = self._cfg(src)
            databases.write(f, "csv", "my people.csv")
            databases.write(f, "csv", "my people.csv")
            cfg = yaml.safe_load(f.read_text())
            self.assertEqual(cfg, {"enrichment": {"database": "csv", "file": "my people.csv"}, "people": {"x": 1}})
            self.assertIn("# note", f.read_text())
            databases.write(f, "apollo")
            self.assertEqual(yaml.safe_load(f.read_text())["enrichment"], {"database": "apollo"})

    def test_csv(self):
        f = self._cfg("First Name,Last Name,Job Title,Company Website,Email,LinkedIn URL\n"
                      "Pat,Doe,VP Sales,https://www.acme.test/,PAT@acme.test,https://linkedin.com/in/pat\n")
        db = people_csv.PeopleCSV(str(f))
        p = db.roster("acme.test")[0][0]
        self.assertEqual((p["name"], p["email"], p["email_source"]), ("Pat Doe", "pat@acme.test", "csv"))
        self.assertEqual(db.roster("other.test")[0], [])
        self.assertEqual(db.reveal_by_name("pat", "doe", "acme.test")["email"], "pat@acme.test")

    def _roster(self, mod, payload, headers=None):
        r = mock.Mock(status_code=200, headers=headers or {}, text="x")
        r.json.return_value = payload
        with mock.patch.object(mod, "call", return_value=r), mock.patch.object(mod, "cached", return_value=None), \
                mock.patch.object(mod, "store"), mock.patch.object(mod, "need"):
            return mod.roster("acme.test")

    def test_apollo_masked_names_and_pages(self):
        ppl, pages, used = self._roster(apollo, {"total_entries": 26, "people": [
            {"id": "1", "first_name": "Pat", "last_name_obfuscated": "Do***e", "title": "VP Sales"}]})
        self.assertEqual((ppl[0]["name"], pages, used), ("Pat Do***e", 2, 0))

    def test_hunter_roster_brings_emails(self):
        ppl, pages, used = self._roster(hunter, {"meta": {"results": 1, "limit": 25}, "data": {"emails": [
            {"value": "Pat@acme.test", "first_name": "Pat", "last_name": "Doe", "position": "VP Sales"}]}},
            {"X-Credits-Used": "1"})
        self.assertEqual((ppl[0]["email"], ppl[0]["email_source"], pages, used), ("pat@acme.test", "hunter", 1, 1.0))

    def test_pdl_free_plan_booleans_are_not_emails(self):
        ppl, _, used = self._roster(pdl, {"total": 2, "data": [
            {"id": "1", "first_name": "pat", "last_name": "doe", "work_email": True, "linkedin_url": "linkedin.com/in/pat"},
            {"id": "2", "first_name": "sam", "last_name": "roe", "work_email": "sam@acme.test"}]})
        self.assertEqual([p["email"] for p in ppl], [None, "sam@acme.test"])
        self.assertEqual((ppl[0]["linkedin_url"], used), ("https://www.linkedin.com/in/pat", 2))


class Contacts(unittest.TestCase):
    P = {"name": "Pat Do***e", "first_name": "Pat", "last_name": "Do***e", "company": "Acme", "provider_id": "1",
         "database": "apollo"}

    def _check(self, person, db, conf="high", name="apollo"):
        with mock.patch.object(s60, "mx_hosts", return_value=["mx.test"]), \
                mock.patch.object(s60, "verify", return_value={"status": "valid", "pass": True}):
            return s60.check(person, "acme.test", conf, set(), ["kitt"], db, name)

    def test_unmasks_name(self):
        db = mock.Mock()
        db.reveal_by_id.return_value = {"email": "pat@acme.test", "first_name": "Pat", "last_name": "Doe", "credits": 1}
        r = self._check(self.P, db)
        self.assertEqual((r["status"], r["name"], r["spend"]["apollo"]), ("send", "Pat Doe", 1))

    def test_linkedin_and_credit_kept_without_email(self):
        db = mock.Mock()
        db.reveal_by_id.return_value = {"email": None, "linkedin_url": "https://linkedin.test/in/pat", "credits": 1}
        r = self._check(self.P, db)
        self.assertEqual((r["status"], r["linkedin_url"], r["spend"]),
                         ("hold_no_email", "https://linkedin.test/in/pat", {"apollo": 1}))

    def test_ids_never_cross_databases(self):
        db = mock.Mock()
        self._check(self.P, db, name="prospeo")
        db.reveal_by_id.assert_not_called()
        db.reveal_by_name.assert_not_called()  # a masked name is useless too

    def test_roster_email_does_not_skip_wrong_company_check(self):
        p = {"name": "Pat Doe", "first_name": "Pat", "company": "Acme", "email": "pat@acme.test"}
        self.assertEqual(self._check({**p, "email_source": "hunter"}, None, "low")["status"], "hold_gate")
        self.assertEqual(self._check(p, None, "low")["status"], "send")  # listed by the exhibitor


class LinkedIn(unittest.TestCase):
    CFG = {"event": {"name": "Expo"}, "linkedin": {"note": "Hi {first_name}, see you at {event}", "followup": "Booth {booth}?"}}
    C = {"key": "acme", "id": "1", "name": "Pat Doe", "first_name": "Pat", "company": "Acme", "booth": "12",
         "title": "VP Sales", "linkedin_url": "https://linkedin.com/in/pat", "status": "hold_no_email",
         "website": "https://acme.test", "email": ""}

    def _choose(self, change=None, conf="high", blocked=()):
        return s96.choose([{**self.C, **(change or {})}], {"acme": {"confidence": conf}}, set(blocked), self.CFG)

    def test_renders(self):
        leads, _ = self._choose()
        self.assertEqual((leads[0]["note"], leads[0]["followup"]), ("Hi Pat, see you at Expo", "Booth 12?"))

    def test_who_is_left_out(self):
        for change, conf, blocked in (({"status": "send"}, "high", ()), ({"status": "hold_suppressed"}, "high", ()),
                                      ({"status": "hold_gate"}, "high", ()), ({"status": "not checked"}, "high", ()),
                                      ({"linkedin_url": ""}, "high", ()), ({"booth": ""}, "high", ()),
                                      ({"first_name": "x" * 300}, "high", ()),
                                      ({}, "low", ()), ({}, "high", ("acme.test",))):
            with self.subTest(change=change, conf=conf, blocked=blocked):
                self.assertEqual(self._choose(change, conf, blocked)[0], [])
        self.assertEqual(len(self._choose({"from_booth": True}, "low")[0]), 1)

    def test_outflo_skips_existing_and_marks_done(self):
        c = mock.Mock()
        c.tool.side_effect = [(False, '{"items": [{"linkedinUrl": "https://www.linkedin.com/in/pat/"}]}'),
                              (False, "ok"), (True, "nope")]
        leads = [{**self.C, "linkedin_url": f"https://linkedin.com/in/{n}", "note": "hi"} for n in ("pat", "sam", "lee")]
        done = []
        with mock.patch.object(outflo, "_Client", return_value=c):
            r = outflo.add_leads("cid", leads, lambda x: done.append(outflo.slug(x["linkedin_url"])))
        self.assertEqual((r["added"], r["skipped"], len(r["failed"]), done), (1, 1, 1, ["pat", "sam"]))

    def test_config_catches_unknown_fields(self):
        self.assertTrue(any("linkedin.note" in e for e in config.check({"linkedin": {"note": "Hi {firstname}"}})))

    def test_masked_twin_merges_into_booth_staff(self):
        got = people.select([{"name": "Pat Doe", "title": "VP Sales", "from_booth": True},
                             {"name": "Pat Do***e", "title": "VP Sales", "provider_id": "1", "database": "apollo"}], PEOPLE)
        self.assertEqual([(p["name"], p["provider_id"]) for p in got], [("Pat Doe", "1")])


class Attendance(unittest.TestCase):
    CFG = {"event": {"name": "Acme Expo 2027", "industry": "pumps"},
           "attendance": {"source": "rapidapi", "keywords": ["Acme Expo 2027"], "days": 30, "press": ["Pump Weekly"]}}
    EX = {"redwatervalve": {"company": "Redwater Valve", "booth": "W1715", "staff": []},
          "summitpumps": {"company": "Summit Pumps", "booth": "1422", "staff": []}}
    TODAY = dt.date(2027, 4, 1)

    def _post(self, text, headline="VP of Sales at Redwater Valve | Houston", kind="user", mentions=(), date="2027-03-25"):
        return {"url": "https://linkedin.test/p", "date": date, "text": text, "mentions": list(mentions),
                "author": {"name": "Pat Doe", "type": kind, "headline": headline, "linkedin_url": "https://linkedin.test/in/pat"}}

    def test_which_posts_count(self):
        for text, date, want in (
                ("I'll be at Acme Expo next week", "2027-03-25", None), ("Find us at #AcmeExpo, booth 12", "2027-03-25", None),
                ("I\u2019ll be at Acme Expo", "2027-03-25", None),
                ("I'll be at Acme Expo 2027", "2027-01-02", "too_old"), ("I'll be at Other Show", "2027-03-25", "not_this_event"),
                ("See you at Acme Expo 2026", "2027-03-25", "past_event"),
                ("Acme Expo 2026 was fun. See you at Acme Expo 2027", "2027-03-25", None),
                ("What a week at Acme Expo", "2027-03-25", "past_event"),
                ("Acme Expo published its list", "2027-03-25", "no_attendance_language")):
            with self.subTest(text=text):
                self.assertEqual(attendance.keep(self._post(text, date=date), self.CFG, self.TODAY), want)

    def _roles(self, **kw):
        return [(r["name"], r["role"], r["exhibitor"]) for r in
                attendance.people([self._post("I'll be at Acme Expo", **kw)], self.CFG, self.EX)]

    def test_who_they_are(self):
        self.assertEqual(self._roles(), [("Pat Doe", "exhibitor", "redwatervalve")])
        self.assertEqual(self._roles(headline="Buyer @ Hale Foods"), [("Pat Doe", "attendee", None)])
        self.assertEqual(self._roles(headline="Editor at Pump Weekly"), [("Pat Doe", "press_or_organiser", None)])
        self.assertEqual(self._roles(headline="Dad of three"), [("Pat Doe", "unplaced", None)])
        self.assertEqual(self._roles(headline="Summit Pumps | Sales"), [("Pat Doe", "exhibitor", "summitpumps")])

    def test_tags(self):
        sam = {"name": "Sam Roe", "linkedin_url": "https://linkedin.test/in/sam"}
        self.assertIn(("Sam Roe", "unplaced", None), self._roles(mentions=[sam]))  # a person tags anyone
        got = attendance.people([{**self._post("Meet us at Acme Expo", kind="company", mentions=[sam]),
                                  "author": {"name": "Summit Pumps", "type": "company", "headline": "", "linkedin_url": ""}}],
                                self.CFG, self.EX)
        self.assertEqual([(r["name"], r["exhibitor"], r["sure"]) for r in got], [("Sam Roe", "summitpumps", False)])

    def test_booth_without_hall_letter(self):
        self.assertEqual(attendance.booth_owner("at booth #1715", self.EX), ("1715", "redwatervalve"))
        self.assertEqual(attendance.booth_owner("no number", self.EX), ("", None))

    def test_attach_is_repeatable(self):
        people_ = attendance.people([self._post("I'll be at Acme Expo", headline="Buyer at Hale Foods")], self.CFG, self.EX)
        ex = copy.deepcopy(self.EX)
        for _ in range(2):
            attendance.attach(ex, {"people": people_})
        self.assertTrue(ex["halefoods"]["attending_only"])
        self.assertEqual(len(ex["halefoods"]["staff"]), 1)

    def test_rapidapi_shape(self):
        p = linkedin_posts.normalise({"url": "u", "postedDate": "2027-03-25 10:00:00", "text": "a", "resharedPost": {"text": "b"},
                                      "author": {"fullName": "Pat Doe", "type": "user", "headline": "h", "url": "x"},
                                      "mentions": [{"firstName": "Sam", "lastName": "Roe", "publicIdentifier": "sam"}]})
        self.assertEqual((p["date"], p["text"], p["mentions"][0]["linkedin_url"]),
                         ("2027-03-25", "a\nb", "https://www.linkedin.com/in/sam"))

    def test_attendees_never_get_exhibitor_wording(self):
        c = {**LinkedIn.C, "exhibiting": "no"}
        got = lambda li: s96.choose([c], {}, set(), {"event": {"name": "Expo"}, "linkedin": li})[0]  # noqa: E731
        self.assertEqual(got({"note": "saw you're exhibiting"}), [])
        self.assertEqual(got({"note": "saw you're exhibiting", "note_attending": "saw you're going"})[0]["note"], "saw you're going")


class Replies(unittest.TestCase):
    def test_smartlead_status(self):
        for rows_, want in (([{}], "sent"), ([{"reply_time": "2027-01-01"}], "replied"),
                            ([{"reply_time": "x", "lead_category": "Out Of Office"}], "sent"),
                            ([{"lead_category": "Interested"}], "positive"), ([{"is_bounced": True}], "bounced"),
                            ([{"reply_time": "x", "is_unsubscribed": True}], "unsubscribed")):
            self.assertEqual(smartlead.status(rows_), want)

    def test_outflo_follows_pages_and_finds_their_message(self):
        lead = lambda n, **kw: {"linkedinUrl": f"https://linkedin.com/in/{n}", "firstName": n, "lastName": "Doe", **kw}  # noqa: E731
        answers = {
            ("outflo_get_campaign_leads", None): {"items": [lead("pat", **{"Reply Status": "Replied"})], "nextCursor": "2"},
            ("outflo_get_campaign_leads", "2"): {"items": [lead("sam", **{"Connection Status": "Connected"})], "nextCursor": None},
            ("outflo_list_conversations", None): {"data": {"conversations": [
                {"id": "c", "attendee": {"urn": "them", "firstName": "Pat", "lastName": "Doe"},
                 "lastMessage": {"text": "ours", "senderUrn": "us"}}]}},
            ("outflo_get_conversation_messages", None): {"data": {"messages": [
                {"text": "yes please", "senderUrn": "them", "sentAt": "2027-04-01T09:00"}, {"text": "ours", "senderUrn": "us"}]}}}
        c = mock.Mock()
        c.tool.side_effect = lambda name, args: (False, json.dumps(answers[(name, args.get("cursor"))]))
        with mock.patch.object(outflo, "_Client", return_value=c):
            got = outflo.replies("cid", ["pat", "sam"])
        self.assertEqual(got["pat"], {"status": "replied", "text": "yes please", "at": "2027-04-01"})
        self.assertEqual(got["sam"]["status"], "accepted")


class Docket(unittest.TestCase):
    CFG = {"slug": "x", "event": {"name": "Expo"}, "icp": {"min_fit": "medium"}}

    def _build(self, replies=None, docket_cfg=None, li="https://linkedin.com/in/pat"):
        ex = {"acme": {"company": "Acme", "booth": "W1204 W1205", "staff": []}, "low": {"company": "Low", "booth": "1", "staff": []}}
        fit = {"acme": {"fit": "high", "exclusion": "none"}, "low": {"fit": "low"}}
        contacts = [{"key": k, "id": k, "name": "Pat Doe", "title": "VP", "linkedin_url": li} for k in ex]
        return docket.build({**self.CFG, "docket": docket_cfg or {}}, ex, fit, contacts, {"people": replies or {}}, "2027-04-01")

    def test_low_fit_only_shows_if_they_answered(self):
        self.assertEqual([c["co"] for c in self._build()["cards"]], ["Acme"])
        self.assertEqual(len(self._build({"low": {"email": {"status": "replied"}}})["cards"]), 2)

    def test_next_steps(self):
        d = self._build({"acme": {"email": {"status": "sent"}, "linkedin": {"status": "positive", "text": "hi"}}})
        self.assertEqual(d["cards"][0]["replies"][0]["next"], "Answer Pat and agree a time, then go to booth W1204.")
        self.assertEqual(len(d["plan"]), 1)
        d = self._build({"acme": {"email": {"status": "unsubscribed"}}})
        self.assertEqual((d["cards"][0]["replies"][0]["next"], d["plan"]), ("Don't follow up with Pat.", []))

    def test_zones(self):
        self.assertEqual(docket.zone("W1204", []), "W 1000s")
        self.assertEqual(docket.zone("512", []), "1–999")
        self.assertEqual(docket.zone("1204", [{"name": "Hall A", "from": 1000, "to": 1999}]), "Hall A")
        self.assertEqual(docket.zone("W1204", [{"name": "West", "prefix": "w"}]), "West")

    def test_other_peoples_text_cannot_run(self):
        d = self._build({"acme": {"email": {"status": "replied", "text": "</script><script>alert(1)</script>"}}}, li="javascript:alert(1)")
        self.assertEqual(d["cards"][0]["team"][0]["li"], "")
        self.assertEqual(s98.render(d).count("</script>"), 1)


class DemoEndToEnd(unittest.TestCase):
    def test_demo(self):
        out = subprocess.run([sys.executable, str(ROOT / "run.py"), "demo"], capture_output=True, text=True,
                             cwd=ROOT, env={**os.environ, "DEMO_MODE": "1"}, timeout=180)
        self.assertEqual(out.returncode, 0, out.stderr)
        for s in ("show-infrastructure booths dropped", "45 done: 1 corrected", "hold_gate 1", "hold_suppressed",
                  "attendee 1, exhibitor 2", "98 docket", "DEMO DONE"):
            self.assertIn(s, out.stdout)


if __name__ == "__main__":
    unittest.main()
