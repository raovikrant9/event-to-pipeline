# event-to-pipeline

Turn **any trade show or conference** into a worked sales pipeline, and a page to work the floor from. Give it the exhibitor list,
describe who you sell to in one YAML file, and it finds every exhibitor's real website, reads it,
judges which exhibitors fit your ICP (with a reason for each), picks the right people at the ones
that do (booth staff first), and gives you verified emails that are safe to send, as CSVs or
straight into a sequencer. It can also find people who said on LinkedIn that they're going, read back
who answered, and build a **docket**: one HTML page for your phone, with replies first, then every booth.

<img src="docs/images/docket.png" width="720" alt="The demo docket on a phone: what to do first, a reply with the next step, and a person going without a booth. All names are invented.">

```
 exhibitor list ──▶ 10 exhibitors ──▶ 20 resolve ──▶ 30 research ──▶ 40 fit ──▶ 45 recheck
 CSV / ExpoCAD /     clean, dedupe,    name → real      read the        LLM judges   second look at
 MapYourShow         drop non-booths   website +        website for     against      doubtful website
 (+ booth staff)                       confidence       sales signals   your ICP     matches
                                                                           │
             ┌─────────────────────────────────────────────────────────────┘
             ▼
       50 people ──────────▶ 60 contacts ─────────────────────────▶ 90 export ──▶ 95 push
       booth staff + roster,   suppression → email → quality gate     exhibitors,   SmartLead
       persona rules           → MX → verifiers → send | hold_<why>   contacts,     96 linkedin
                                                                      sequencer CSV  Outflo (optional)
                                                                                         │
 15 attendance (optional): people posting on LinkedIn                                     ▼
 that they're going join the list after stage 10                       98 docket ◀── 97 replies
```

Built for **GTM engineers, RevOps teams and outbound agencies** who work events for themselves
or for clients: the same code runs a packaging expo for a materials supplier and a plant
maintenance show for a sales-training firm. Only the config changes.

**Contents:** [Try it](#try-it-in-2-minutes-no-api-keys) · [Setup](#setup) ·
[Getting the exhibitor list](#getting-the-exhibitor-list) · [Run an event](#run-it-on-your-event) ·
[Stages](#what-each-stage-does) · [Emails](#when-a-contact-is-sendable) · [Outputs](#outputs) ·
[Config](#config) · [Swap a provider](#swapping-a-provider) · [Design choices](#design-choices) ·
[Troubleshooting](#troubleshooting) · [Repo map](#repo-map)

---

## Try it in 2 minutes (no API keys)

```bash
git clone <this repo> && cd event-to-pipeline
python3 -m pip install -r requirements.txt
python3 run.py demo
```

The demo runs every stage on an invented event: fictional exhibitors on reserved `.test` domains,
invented booth staff and people, and offline fake providers ([etp/providers/demo.py](etp/providers/demo.py))
whose fake websites contain the phrases real ones would. Nothing is fetched or spent. The demo
list is built to hit every path you'll meet at a real event:

- sponsor labels in names, show-office and stage "booths", the same company listed twice,
- an exhibitor whose name collides with a consumer brand (stage 45 catches and fixes it),
- a software vendor, an association and an online store (judged low fit, with the reason),
- booth staff from a portal export, including a shared `info@` inbox (held by the quality gate),
- an existing customer on the suppression list,
- LinkedIn posts: an exhibitor's VP, someone going without a booth, trade press, last year's recap,
- replies on both channels, so the docket has something to show.

```
10 exhibitors: 24 rows -> 20 unique exhibitors, 3 show-infrastructure booths dropped, 3 booth staff attached
15 done: 5 people | attendee 1, exhibitor 2, press_or_organiser 1, unplaced 1
40 done: high 11, medium 4, low 6
45 done: 1 corrected to a better-matching website
50 done: 40 people | sales_leader 32, field_manager 8
60 done: send 14, hold_unverified 5, hold_no_email 12, hold_no_mx 6, hold_gate 1, hold_suppressed 2
98 docket: 16 companies, 41 people, 15 answers -> exports/demo-industrial-expo-2027_docket.html
```

Open `exports/demo-*_docket.html` in a browser first. Then open `exports/demo-*_exhibitors.csv` and read `fit` and `fit_reason`, then `*_contacts.csv` and
read `status` and `hold_reason`. Every decision is written down.

---

## Setup

**Needs:** Python 3.9+, three dependencies (`requests`, `PyYAML`, `beautifulsoup4`).

```bash
python3 -m pip install -r requirements.txt
cp .env.example .env                                                        # add your keys
python3 run.py init --from config/examples/industrial-equipment-show.yaml   # creates config/event.yaml
```

### API keys

| Key | Used for | Rough cost |
|---|---|---|
| `SERPER_API_KEY` | finding each exhibitor's website, stages 20 + 45 ([serper.dev](https://serper.dev)) | ~$1 per 1,000 searches; up to 2 per exhibitor without a website |
| `LLM_API_KEY` | the fit judge, stage 40 + 45. Any OpenAI-compatible API; DeepSeek by default (`LLM_BASE_URL`, `LLM_MODEL` to change) | well under a cent per exhibitor on DeepSeek |
| **one of** `PROSPEO_API_KEY`, `APOLLO_API_KEY`, `HUNTER_API_KEY`, `PDL_API_KEY`, or none with a CSV export | company rosters and work emails, stages 50 + 60, from [the database you have](#your-contact-database) | differs a lot: [comparison](docs/CONFIG.md#enrichment-your-contact-database-stages-50--60) |
| `KITT_API_KEY` / `MILLIONVERIFIER_API_KEY` | email verification, stage 60 (the ones listed in `contacts.verifiers`) | paid per check (see their pricing) |
| `SMARTLEAD_API_KEY` | optional push to a campaign, stage 95 | your plan |
| `RAPIDAPI_KEY` | optional LinkedIn post search, stage 15, through a third-party scraper on [RapidAPI](https://rapidapi.com) | 1 call per 10 posts, your plan |
| `OUTFLO_API_KEY` | optional LinkedIn push, stage 96 | your plan |

You only need keys for the stages you run: stages 10–45 (the "is this floor worth it?" question)
need only Serper and an LLM. Every paid stage prints its cost and stops unless you pass
`--spend`. Searches, website reads, LLM verdicts and rosters are cached in `data/`, so re-running
never pays twice.

### Your contact database

Use whichever one you already pay for. `init` asks, and you can change it any time:

```bash
python3 run.py database                    # lists the choices
python3 run.py database apollo             # prospeo | apollo | hunter | pdl
python3 run.py database csv people.csv     # anything else: ZoomInfo, Cognism, Clay, a CRM export...
```

Stages 10-45 don't need one, so you can judge the floor before deciding.

---

## Getting the exhibitor list

Start with `python3 run.py detect https://<event website>` (free). It tells you which exhibitor
platform the event uses, the best candidate list pages, whether the list is behind a login,
whether it's a virtualised grid (a copy-paste would be partial), and how many exhibitors the site
advertises, so you can check your list is complete.

| Where the list lives | Config | How |
|---|---|---|
| Any CSV (organiser export, copy-paste, a Clay table) | `source.type: csv` | Column names are matched loosely: company/exhibitor/name, booth, website, email, city, state, country. No header? Column 1 = company, column 2 = booth. |
| An **ExpoCAD** floorplan (`*.expocad.com`) | `source.type: expocad` + `source.url` | Pulls the full public directory plus the floorplan, and keeps exhibitors that are on the floor but missing from the directory, flagged. ([etp/extractors/expocad.py](etp/extractors/expocad.py)) |
| A **MapYourShow** exhibitor portal you're logged into | `source.type: mapyourshow` or `source.booth_staff` | Paste [mapyourshow_snippet.js](etp/extractors/mapyourshow_snippet.js) into the browser console on the exhibitor list. It downloads every listed booth contact (name, title, email, LinkedIn) as JSON. Or save detail pages as HTML into a folder. ([etp/extractors/mapyourshow.py](etp/extractors/mapyourshow.py)) |
| Anything else (Swapcard, Cvent, a2z, an event app) | `source.type: csv` | Export from the platform, or copy the list into a CSV. |

Two things that bite:

- **Lists copied from a rendered page are often partial.** Many exhibitor pages only render the
  rows on screen. Stage 10 warns when whole letters of the alphabet are missing or the list is much
  shorter than `source.expected_count`.
- **Booth-staff coverage is uneven.** Many exhibitors list nobody, and the LinkedIn link is often
  the company page (those are dropped). Booth staff are a bonus on top of the roster, not a
  replacement for it.

Only extract from portals you have legitimate access to (as an exhibitor or attendee), follow
the event's terms, and use what you get to contact people about the event.

---

## Who's going, from LinkedIn (optional)

Add an `attendance:` section to the config with the names people use for the event, and stage 15 searches
LinkedIn posts for them. It keeps recent posts where someone says they'll be there, then places each person:

| Who | What happens |
|---|---|
| Works at an exhibitor (their headline says so, or the company tagged them) | joins that exhibitor's people, ahead of others with the same persona |
| Works somewhere that isn't exhibiting | the company is judged against your ICP like any exhibitor. Only the person going is contacted, with their own wording |
| Press or organiser, or no clear company | listed in `exports/<slug>_attendance.csv` for you to read, never contacted |

Most people post in the last two weeks before a show, so run it again then with
`python3 run.py stage s15_attendance --spend --force`, followed by `python3 run.py all --spend`. Only new
people are worked; anyone already picked is kept.

**Before you turn it on:** this relies on a third-party scraper. Those break when LinkedIn changes, and
collecting posts this way may be against LinkedIn's terms, so it's off unless you configure it. You can
also collect posts yourself and use `source: csv`.

---

## Run it on your event

1. **Point `source:` at the list** and fill in `event:` (name and industry, in words).
2. **Describe your ICP in `icp:`**: what you sell and to whom, what a good and a bad fit look like,
   and hard exclusions (software, associations, competitors...). This is the fit judge's brief.
3. **Judge the floor first** (cheap: searches + LLM calls, no people data):
   ```bash
   python3 run.py all                              # stage 10 runs; each paid stage shows its cost and stops
   python3 run.py stage s20_resolve --spend --limit 10
   python3 run.py stage s30_research --limit 10
   python3 run.py stage s40_fit --spend --limit 10
   python3 run.py export                           # read fit + fit_reason for those 10
   ```
   If the verdicts look wrong, sharpen `icp:` and re-run stage 40 with `--force` (website reads are cached).
4. **Then the whole floor, people and emails:**
   ```bash
   python3 run.py all --spend
   python3 run.py status                           # fit counts, people, email decisions, spend per stage
   python3 run.py export                           # exports/<slug>_exhibitors / _contacts / _sequencer.csv
   ```
5. **Send:** import `exports/<slug>_sequencer.csv` into your sequencer, or push to SmartLead:
   ```bash
   python3 run.py push --campaign <id>             # dry run: shows what would go
   python3 run.py push --campaign <id> --confirm   # uploads; the campaign still won't send until you start it
   ```
6. **LinkedIn for the rest (optional):** people with a profile but no usable email can go to an
   [Outflo](https://outflo.io) campaign, with the messages from `linkedin:` in your config.
   One-time setup: [docs/LINKEDIN.md](docs/LINKEDIN.md).
   ```bash
   python3 run.py linkedin                              # dry run: who, their messages, who was left out and why
   python3 run.py linkedin --campaign <uuid> --confirm  # adds them; nothing sends until you launch it in Outflo
   ```
7. **The docket:** read the answers back, then build the page you take to the show. Repeat both each morning.
   ```bash
   python3 run.py replies    # from the SmartLead and Outflo campaigns you pushed to (read-only)
   python3 run.py docket     # writes exports/<slug>_docket.html: send it to your phone
   ```
   It's one file with no server: replies and next steps, booths in number order, people seen going, side
   events, search, and Talked / Booked / Follow up buttons that save in that browser only. Skip `replies`
   before any outreach and it's a plain target list. It contains names and messages, so don't publish it.

---

## What each stage does

| Stage | What it does | Cost |
|---|---|---|
| **10 exhibitors** | Loads the list, strips sponsor labels, drops show-infrastructure booths (registration, lounges, stages), merges duplicates (booths and staff combined), attaches booth staff, warns if the list looks partial. | free |
| **15 attendance** | Optional. Finds LinkedIn posts from people going, and adds them to their exhibitor, or adds their company if it isn't exhibiting. | 1 RapidAPI call per 10 posts |
| **20 resolve** | Finds each exhibitor's website: from the list or a company email if present, otherwise Serper. Candidates are scored on name/domain match (exact, prefix, acronym), position and homepage-ness; directories, social sites and event platforms never win. Each result gets a confidence (high/medium/low/none). | ≤2 searches per exhibitor without a site |
| **30 research** | Reads the homepage plus up to 5 subpages picked by link text (products, find-a-rep, distributors, careers, shop), and records which phrases from each `research.signals` family appear. | free |
| **40 fit** | An LLM judges each exhibitor against your `icp:` from that evidence: what they sell, to whom, category, relevant to the event or not, **fit** (high/medium/low), hard exclusion, one-line reason, evidence, confidence. | 1 LLM call each |
| **45 recheck** | Re-checks doubtful matches (judged not relevant to the event, low-confidence website, unreadable site) with the industry forced into the search. A new website is accepted only if it's a better match. | ≤2 searches + 1 LLM call per suspect |
| **50 people** | For exhibitors at `icp.min_fit` or better: booth staff, then the company roster from your contact database (no title filter), classified by your persona rules, booth staff first, capped per company. | depends on the database |
| **60 contacts** | Suppression → email (portal, or your database) → free quality gate → MX → verifiers. Ends in `send` or a `hold_<reason>`. | depends on the database + 1 check per verifier |
| **90 export** | Three CSVs: exhibitors (best fit first), contacts (every decision), sequencer (sendable only). | free |
| **95 push** | Sendable contacts not pushed before → a SmartLead campaign. Dry run unless `--confirm`; never starts the campaign. People who aren't exhibiting go separately, with `--attendees`. | your plan |
| **96 linkedin** | People with a LinkedIn profile but no usable email → an Outflo campaign. Leaves out anyone suppressed or possibly at the wrong company. Dry run unless `--confirm`; never launches the campaign. | your plan |
| **97 replies** | Reads who answered from SmartLead and Outflo, or from a CSV. | free |
| **98 docket** | One HTML page for the floor: replies first, then booths. | free |

Each stage is one file in [stages/](stages/), documented at the top, and writes one JSON file in
`data/<slug>/` keyed by exhibitor. Re-running a stage only does what's missing; `--force` redoes it.

## When a contact is sendable

The checks run cheapest first, so money is only spent on people who can still pass:

| Check | Fails as | Cost |
|---|---|---|
| Company domain on the suppression list | `hold_suppressed` | free |
| No email from the portal and none in your database | `hold_no_email` | depends on the database |
| The email itself is suppressed | `hold_suppressed` | free |
| **Quality gate**: low-confidence website match, role mailbox (`info@`, `sales@`...), person name = company name, no usable first name | `hold_gate` + `hold_reason` | free |
| Email domain has no MX records | `hold_no_mx` | free (DNS) |
| Any verifier in `contacts.verifiers` doesn't pass it (Kitt `valid`, MillionVerifier `ok`) | `hold_unverified` | 1 check per verifier, stops at the first fail |
| everything passed | **`send`** | |

The quality gate exists because a verified address can still be the wrong person entirely: when
stage 20 matches the wrong company, everything downstream is about a stranger, and the email
would tell them you saw them at a show they never attended. Those mismatches cluster in the
low-confidence bucket, so it's held for a human look. Emails the exhibitor itself listed on the
portal skip that check, since they came from the exhibitor.

## Outputs

| File | Contents |
|---|---|
| `exports/<slug>_exhibitors.csv` | `company, booth, website, url_confidence, what_they_sell, who_they_sell_to, category, relevant_to_event, fit, exclusion, fit_reason, evidence, confidence, people, sendable, city, state, country, source` |
| `exports/<slug>_contacts.csv` | `company, booth, fit, persona, name, first_name, last_name, title, from_booth, linkedin_url, email, email_source, status, hold_reason, verification, esp` |
| `exports/<slug>_sequencer.csv` | `email, first_name, last_name, company_name, website, title, linkedin_url, booth, persona, what_they_sell, fit_reason, event, exhibiting, seen_going` (sendable only; from `booth` on they work as merge variables). Filter on `exhibiting` before writing "saw you're exhibiting" |
| `exports/<slug>_attendance.csv` | everyone stage 15 saw going, their role, and the post |
| `exports/<slug>_docket.html` | the page for the floor |
| `data/<slug>/*.json` | one file per stage: the raw results, re-used on every run; `spend.json` is the spend ledger |

## Config

One YAML file per event, `config/event.yaml` by default. Full reference in
[docs/CONFIG.md](docs/CONFIG.md). Two worked examples:

- [industrial-equipment-show.yaml](config/examples/industrial-equipment-show.yaml): a sales-training
  firm at an industrial show, reaching sales leaders (the demo uses this one)
- [food-processing-expo.yaml](config/examples/food-processing-expo.yaml): a packaging supplier at a
  food processing expo, reaching packaging, operations and procurement people; ExpoCAD source

## Swapping a provider

Stages never call a vendor directly; they import from
[etp/providers/__init__.py](etp/providers/__init__.py), which lists the interface (`search`,
`fetch`, `llm_json`, `mx_hosts`, `verify`, `add_leads`, `linkedin_add_leads`,
`search_posts`, `email_replies`, `linkedin_replies`). To use Bing for
search, another verifier or another sequencer, write a function with the same inputs and return
shape and point the interface at it. Contact databases are a config choice; to add one, write a
module like [etp/providers/apollo.py](etp/providers/apollo.py) and list it in
[etp/providers/databases.py](etp/providers/databases.py).
[etp/providers/demo.py](etp/providers/demo.py) is a complete second implementation to copy from.
The LLM needs no code change at all: set `LLM_BASE_URL` and `LLM_MODEL` to any OpenAI-compatible
API (OpenAI, Groq, Together, a local Ollama or vLLM server).

## Using it with Claude Code

[CLAUDE.md](CLAUDE.md) tells Claude Code how to drive the repo: start with `detect`, test on
`--limit 10` and show the verdicts before spending on the whole floor, ask before `--spend` and
before any push. So you can say "here's the exhibitor page for next month's show, find the ones
that fit us and the sales leaders at each" and approve each spend when it asks.

## Design choices

- **The event and the ICP are config, not code.** A new show or a new client is a new YAML file.
- **Free before paid, cost before spend.** Websites from the list before searches, website reads
  before LLM calls, the free quality gate before paid verification; every paid stage stops to show
  its cost.
- **Doubt is a first-class state.** Every website match carries a confidence, doubtful ones get a
  second look, and low-confidence matches never reach a sequencer without a human.
- **Pull the roster, classify yourself.** Provider title filters are literal and miss most of a
  sales org; regex personas over the full roster don't.
- **A throttled request is not an empty result.** Rate-limit errors are retried and then raised,
  never recorded as "nobody works there".
- **Everything is explained.** Fit has a reason and evidence; every held contact has a reason.
- **Resumable everywhere.** Results are saved every 10 items; a crash or Ctrl-C loses nothing.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No config at config/event.yaml` | `python3 run.py init --from config/examples/<one>.yaml` |
| `WARNING: no exhibitors starting with ...` | the list is probably partial: see [Getting the exhibitor list](#getting-the-exhibitor-list) |
| many exhibitors resolve to the wrong site | make `event.industry` more specific (it goes into searches); stage 45 re-checks the doubtful ones |
| fit verdicts feel off | sharpen `icp.good_fit` / `bad_fit` / `exclusions`, then `python3 run.py stage s40_fit --spend --force` |
| `N exhibitors with nobody matching` | persona patterns too narrow, or small companies: add an `only_small` owner persona |
| lots of `hold_unverified` | normal for catch-all domains; see the `verification` column. One verifier = more sends and more bounces |
| `Missing keys: ...` | add them to `.env`, or try things offline with `DEMO_MODE=1` |
| ExpoCAD: `directory returned nothing` | check the floorplan URL ends in `/Events/<code>/index.html` |

## Repo map

```
run.py                       the one command (python3 run.py -h)
etp/
  common.py                  settings (.env), state files, name + domain normalisation
  config.py                  loads + validates the event config
  fit.py                     the fit judge's prompt, built from your config
  people.py                  persona rules for picking people
  gate.py                    the free quality gate
  attendance.py              which LinkedIn posts count, and who's in them
  docket.py                  builds the docket's data (templates/docket.html is its layout)
  runner.py                  spend gate, spend ledger, resumable thread pool
  providers/                 interface (__init__), serper, web, llm, verify, smartlead, outflo, linkedin_posts, demo;
                             databases (the choice): prospeo, apollo, hunter, pdl, people_csv
  extractors/                csv_list, expocad, mapyourshow (+ browser snippet), detect
stages/                      s10_exhibitors … s98_docket, one file per stage
config/examples/             two worked event configs
examples/demo/               the invented exhibitor list, booth staff and LinkedIn posts the demo uses
docs/CONFIG.md               every config field explained
docs/LINKEDIN.md             Outflo campaign setup
tests/                       unit tests + demo end-to-end (python3 -m unittest discover tests)
data/, exports/              your data (git-ignored)
```

## License

MIT. See [LICENSE](LICENSE). Respect each event's and each data provider's terms, and the privacy
and anti-spam rules where you operate (CAN-SPAM, GDPR, CASL...): keep the suppression list
current and honour opt-outs. `data/` and `exports/` hold personal data; treat them accordingly.
