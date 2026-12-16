"""Demo providers: the whole provider interface answered offline with invented data.

On with DEMO_MODE=1 (or `python run.py demo`). Every company lives on the reserved `.test`
TLD and every person is made up, so nothing here can touch a real business or a real inbox.
Output is deterministic, which keeps the demo and the tests repeatable.

How the fake web works: a company's kind (manufacturer, distributor, software...) is read
from words in its name, and its "website" contains the phrases a real site of that kind
would. The fake LLM then judges from those phrases, so the demo exercises the real resolve,
research, fit and quality-gate code paths, not shortcuts.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

from ..common import ROOT, company_key


def _h(*parts) -> int:
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest(), 16)


KINDS = [  # (kind, name words) checked in order
    ("software", ("software", "cloud", "analytics", "digital")),
    ("association", ("association", "society", "institute", "council")),
    ("ecommerce", ("direct", "online", "store", "outlet")),
    ("distributor", ("supply", "distribution", "wholesale")),
    ("contractor", ("services", "mechanical", "contracting")),
]
PAGES = {
    "manufacturer": "We design and manufacture {what}. Find a rep in your territory. Our regional sales managers "
                    "and sales engineers visit your plant. Request a quote. Careers: territory sales manager, "
                    "outside sales representative.",
    "distributor": "Authorized distributor of {what} from leading brands. Branch locator: 14 locations. "
                   "Contact sales for pricing. Our account managers call on contractors.",
    "contractor": "Regional service contractor for {what}. Our estimators and business development team "
                  "schedule site walks. Request a quote.",
    "software": "The cloud SaaS platform for {what}. Book a demo. Pricing per user per month. Free trial.",
    "association": "A member association advancing {what}. Join today, annual conference, certification "
                   "courses and member directory.",
    "ecommerce": "Shop {what} online. Add to cart, free shipping on orders over $99, checkout in seconds.",
}
WHAT = ["industrial pumps and valves", "conveyor systems", "air compressors", "packaging machinery",
        "safety equipment", "motion control components", "fluid handling systems", "dust collection systems"]


def kind_of(text: str) -> str:
    t = (text or "").lower()
    for kind, words in KINDS:
        if any(w in t for w in words):
            return kind
    return "manufacturer"


def _domain(company: str) -> str:
    return company_key(company) + ".test"


# ---------------------------------------------------------------- web ----
def search(q: str, num: int = 8) -> list[dict]:
    name = (q.split('"')[1] if '"' in q else q.split(" official")[0]).strip()
    key = company_key(name)
    results = []
    # One name collides with a consumer brand, like real life: the first query finds the
    # wrong site and only the industry-forced query in the recheck stage finds the right one.
    if key.startswith("summit") and (q.endswith("official website") or q.endswith(" company")):
        results.append({"title": "Summit Hair Care | Shampoo & Styling", "link": "https://summithaircare.test/",
                        "snippet": "Salon-quality shampoo and conditioner."})
    else:
        results.append({"title": f"{name} | Official site", "link": f"https://www.{_domain(name)}/",
                        "snippet": f"{name}: {WHAT[_h(key) % len(WHAT)]}."})
    results.append({"title": f"{name} - company profile", "link": f"https://directory.example.com/{key}",
                    "snippet": "Company profile and contacts."})
    return results[:num]


def fetch(url: str) -> str | None:
    host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    if host == "summithaircare.test":
        return "<html><body><h1>Summit Hair Care</h1><p>Shop shampoo online. Add to cart.</p></body></html>"
    key = host.removesuffix(".test")
    if _h("down", key) % 13 == 0:
        return None  # some sites block scrapers; the pipeline must cope
    path = url.split(host, 1)[-1]
    body = PAGES[kind_of(key)].format(what=WHAT[_h(key) % len(WHAT)])
    nav = ('<a href="/products">Products</a> <a href="/find-a-rep">Find a rep</a> '
           '<a href="/careers">Careers</a> <a href="/about">About</a>') if path in ("", "/") else ""
    return f"<html><body><nav>{nav}</nav><main><p>{body}</p></main></body></html>"


def llm_json(system: str, user: str) -> dict:
    m = re.search(r"COMPANY: (.+)", user)
    company = m.group(1).strip() if m else "?"
    text = user.lower()
    if "summit hair care" in text or "shampoo" in text:
        return {"what_they_sell": "Shampoo and hair-care products", "who_they_sell_to": "consumers",
                "category": "other", "relevant_to_event": False, "fit": "low", "exclusion": "wrong_company",
                "fit_reason": "A hair-care brand at an industrial show: the website lookup probably hit the "
                              "wrong company.", "evidence": "consumer shop", "confidence": "low"}
    kind = ("software" if "saas" in text else "association" if "member association" in text
            else "ecommerce" if "add to cart" in text else "distributor" if "authorized distributor" in text
            else "contractor" if "service contractor" in text else "manufacturer" if "find a rep" in text
            else "unclear")
    what = next((w for w in WHAT if w in text), "industrial products")
    verdicts = {
        "manufacturer": ("high", "none", "Direct outside sales team (rep locator, territory managers) selling "
                                         f"{what} on quotes."),
        "distributor": ("medium", "none", "Distributor with account managers and branches; sells through a channel."),
        "contractor": ("medium", "none", "Regional contractor whose estimators sell on site."),
        "software": ("low", "software", "The product is software, sold by remote demo."),
        "association": ("low", "association", "A member association, not a seller."),
        "ecommerce": ("low", "ecommerce_retail", "Sells self-serve online; no outside sales motion."),
        "unclear": ("low", "unclear", "Website could not be read; not enough evidence."),
    }
    fit, excl, why = verdicts[kind]
    return {"what_they_sell": what.capitalize() if kind != "unclear" else "Unknown",
            "who_they_sell_to": "plant and maintenance managers", "category": kind,
            "relevant_to_event": kind not in ("unclear",), "fit": fit, "exclusion": excl,
            "fit_reason": f"{company}: {why}", "evidence": "demo site text",
            "confidence": "low" if kind == "unclear" else "high"}


# ---------------------------------------------------------------- people ----
FIRST = ["Alex", "Jordan", "Sam", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn",
         "Drew", "Reese", "Parker", "Rowan", "Skyler", "Emerson", "Hayden", "Kendall", "Logan", "Blake"]
LAST = ["Mercer", "Okafor", "Lindqvist", "Ramos", "Hale", "Novak", "Castillo", "Brandt", "Iyer", "Whitlock",
        "Moreau", "Tanaka", "Osei", "Kowalski", "Fairbanks", "Delgado", "Achterberg", "Sato", "Quill", "Varga"]
TITLES = ["VP of Sales", "Director of Sales", "National Sales Manager", "Regional Sales Manager",
          "Territory Manager", "Outside Sales Representative", "Sales Engineer", "Marketing Manager",
          "Controller", "Executive Assistant", "Plant Manager", "President", "Inside Sales Representative",
          "Vice President, Business Development", "Customer Service Representative", "Owner",
          "Area Sales Manager", "Director of Marketing", "HR Generalist", "Applications Engineer"]


LABEL, KEY, PAGE_SIZE, ROSTER_COST = "demo database", None, 25, 1
COST_NOTE = "invented people, nothing spent"


def roster(domain: str, page: int = 1):
    if page > 1:
        return [], 1, 0
    people = []
    for k in range(6 + _h("size", domain) % 10):
        m = _h("p", domain, k)
        first, last = FIRST[m % 20], LAST[(m // 20) % 20]
        people.append({"provider_id": f"demo|{first.lower()}.{last.lower()}@{domain}|{m % 10**6}",
                       "first_name": first, "last_name": last, "name": f"{first} {last}",
                       "title": TITLES[(m // 400) % len(TITLES)],
                       "linkedin_url": f"https://linkedin.test/in/{first.lower()}-{last.lower()}-{m % 10**4}"})
    return people, 1, 1


def reveal_by_id(provider_id: str) -> dict:
    if _h("e", provider_id) % 6 == 0 or not provider_id.startswith("demo|"):
        return {"email": None, "status": "no_match"}
    return {"email": provider_id.split("|")[1], "status": "verified"}


def reveal_by_name(first: str, last: str, domain: str) -> dict:
    if _h("n", first, last, domain) % 5 == 0:
        return {"email": None, "status": "no_match"}
    return {"email": f"{first.lower()}.{last.lower()}@{domain}", "status": "verified",
            "linkedin_url": f"https://linkedin.test/in/{first.lower()}-{last.lower()}"}


def mx_hosts(domain: str) -> list[str]:
    return [["aspmx.l.google.test"], ["acme.mail.protection.outlook.test"], ["aspmx.l.google.test"],
            ["mx1.pphosted.test"], [], ["aspmx.l.google.test"]][_h("mx", domain) % 6]


def verify(email: str, name: str) -> dict:
    n = _h("v", name, email)
    if name == "kitt":
        status = ["valid", "valid", "valid", "valid", "valid", "valid", "catch_all", "invalid"][n % 8]
        return {"status": status, "pass": status == "valid"}
    status = ["ok", "ok", "ok", "ok", "catch_all", "unknown"][n % 6]
    return {"status": status, "pass": status == "ok"}


def add_leads(campaign_id: str, leads: list[dict]) -> int:
    raise SystemExit("Pushing to a sequencer is disabled in demo mode.")


# ---------------------------------------------------------------- linkedin posts and replies ----
def search_posts(keyword: str, page: int) -> tuple[list[dict], int]:
    posts = json.loads((ROOT / "examples" / "demo" / "linkedin_posts.json").read_text())
    for p in posts:  # dated relative to today, so the demo never goes stale
        p["date"] = (dt.date.today() - dt.timedelta(days=p.pop("days_ago"))).isoformat()
    return (posts, len(posts)) if page == 1 else ([], len(posts))


EMAIL_ANSWERS = [
    ("positive", "Happy to talk. I'm at the booth most of Wednesday, mornings are quieter."),
    ("sent", ""), ("replied", "Who else in our industry have you worked with?"), ("sent", ""), ("sent", ""),
    ("negative", "We run our training in-house, so this isn't for us."), ("sent", ""),
]
LINKEDIN_ANSWERS = [("accepted", ""), ("sent", ""), ("replied", "Thanks for reaching out. Stop by and say hello."),
                    ("sent", ""), ("sent", "")]


def _answers(people: list[str], answers: list[tuple]) -> dict[str, dict]:
    today = dt.date.today().isoformat()
    picked = {p: answers[i % len(answers)] for i, p in enumerate(sorted(people))}
    return {p: {"status": s, "text": t, "at": "" if s == "sent" else today} for p, (s, t) in picked.items()}


def email_replies(campaign_id: str, emails: list[str]) -> dict[str, dict]:
    return _answers(emails, EMAIL_ANSWERS)


def linkedin_replies(campaign_id: str, profiles: list[str]) -> dict[str, dict]:
    return _answers(profiles, LINKEDIN_ANSWERS)
