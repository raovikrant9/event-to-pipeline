# Config reference (`config/event.yaml`)

One YAML file per event. It's the only thing you change to run a new show or a new client.
Start from an example:

```bash
python run.py init --from config/examples/industrial-equipment-show.yaml    # or food-processing-expo.yaml
```

Every command checks the config first and lists any problems before it runs.

---

## `slug` (required)

Lower-case letters, digits and dashes. Names the state folder (`data/<slug>/`) and the exports.
Each event gets its own folder, so several can run side by side.

## `event` (required)

| Key | Meaning |
|---|---|
| `name` | the event's name. Goes into the fit prompt and the sequencer CSV's `event` column. |
| `industry` | what the event is about, in plain words ("food and beverage processing, packaging"). Used in website searches to tell same-named companies apart, and by the fit judge to decide `relevant_to_event`. Be specific: it matters more than it looks. |
| `start`, `end`, `venue` | optional: dates as `YYYY-MM-DD`, and the place. Shown on the docket. The year also tells stage 15 last year's posts from this year's. |
| `noun` | optional: "show", "conference", "expo". For your copy; use the word the industry uses. |

## `source`: where the exhibitor list comes from (stage 10)

| Key | Meaning |
|---|---|
| `type` | `csv`, `expocad` or `mapyourshow` |
| `path` | `csv`: the file. `mapyourshow`: the JSON the browser snippet downloads, or a folder of saved detail pages. |
| `url` | `expocad`: the floorplan URL, `https://<host>.expocad.com/Events/<code>/index.html` |
| `booth_staff` | optional: a MapYourShow export whose booth contacts are attached to matching exhibitors (any source type) |
| `expected_count` | optional: the exhibitor count the event advertises. Stage 10 warns if your list is under 90% of it. |

How to get each kind of list: README, [Getting the exhibitor list](../README.md#getting-the-exhibitor-list).

## `attendance`: people posting that they're going (stage 15, optional)

```yaml
attendance:
  source: rapidapi        # or csv, with `file:`
  keywords: [Acme Expo, AcmeExpo 2027]
  days: 30
  max_pages: 10
  press: [Acme Weekly]
```

| Key | Meaning |
|---|---|
| `source` | `rapidapi` (a third-party LinkedIn scraper, needs `RAPIDAPI_KEY`) or `csv` (posts you collected) |
| `keywords` | every name people use for the event. A post must contain one; years and `#` are ignored when matching |
| `days` | ignore posts older than this when collected (default 30) |
| `max_pages` | pages of 10 posts per keyword, 1 call each (default 10) |
| `press` | trade press and organisers to leave out. Names with words like magazine, media or association already are |
| `file` | `csv` only. Columns: `author_name, author_type, author_headline, author_url, post_url, posted_date, text` |

The rules are plain text matching in `etp/attendance.py`. If the wrong posts get through, adjust them there.

## `icp`: who you sell to (stage 40)

This is the fit judge's brief. It's pasted into the LLM's instructions (see `etp/fit.py`), so
write it the way you'd brief a new SDR.

```yaml
icp:
  product: >
    What you sell, to whom, and why they buy. One paragraph.
  good_fit:
    - what a high-fit exhibitor looks like (one line each)
  bad_fit:
    - what a low-fit one looks like
  exclusions:            # name: rule. If one applies, fit = low and exclusion = that name
    software: the product is software
    competitor: sells what we sell
    wrong_company: the website found is clearly not this exhibitor
  min_fit: medium        # high | medium | low: stages 50-60 only work exhibitors at this fit or better
```

The judge returns, for every exhibitor: `what_they_sell`, `who_they_sell_to`, `category`,
`relevant_to_event`, `fit`, `exclusion`, `fit_reason`, `evidence`, `confidence`. Keep a
`wrong_company` exclusion: it lets the judge flag website mismatches, which stage 45 re-checks.
After changing `icp:`, re-judge with `python run.py stage s40_fit --spend --force`.

## `research`: what to look for on websites (stage 30, optional)

```yaml
research:
  signals:
    outside_sales: [find a rep, territory manager, request a quote]
    ecommerce: [add to cart, checkout]
    hiring_sales: [outside sales representative]   # matched on careers pages only
```

Families and phrases are yours (lower-case, plain substring match). Found phrases are passed to
the fit judge as evidence. A family named `hiring_sales` is matched only against careers/jobs
pages. Leave the section out to use the defaults in `stages/s30_research.py`.

## `enrichment`: your contact database (stages 50 + 60)

```yaml
enrichment:
  database: apollo          # prospeo | apollo | hunter | pdl | csv
  # file: exports/people.csv   # csv only
```

`python run.py init` asks for it; `python run.py database <name>` changes it. Stages 10-45 run without it.

| `database` | Key in `.env` | Roster (stage 50) | Emails (stage 60) |
|---|---|---|---|
| `prospeo` | `PROSPEO_API_KEY` | 1 credit per page of 25 | 1 credit per email found |
| `apollo` | `APOLLO_API_KEY` | free, but last names are masked until stage 60 | 1 credit per person enriched, even when only a LinkedIn URL comes back |
| `hunter` | `HUNTER_API_KEY` | emails included. Lists only people Hunter has an address for (10 per company on free plans) | booth staff only, charged when found |
| `pdl` | `PDL_API_KEY` | 1 credit per **person** (25 per full page), emails included on paid plans | booth staff only, 1 credit per match |
| `csv` | none | read from `file` | read from `file` |

Costs were taken from each vendor's docs; check them against your plan.

**`csv` is for every other database** (ZoomInfo, Cognism, Clay, Lusha, a CRM). Run stages 10-45 and
`export`, look up the good-fit companies in your tool, export the people, and point `file` at it. It
needs a name, a title, and a company website or work email column; LinkedIn URL is optional.

With `hunter` and `csv` the roster is not the whole company, so `small_company_max` can mistake a big
company for a small one. Set it to 0 if that matters.

## `people`: who to reach at each exhibitor (stage 50)

```yaml
people:
  per_company_cap: 3
  max_pages: 1              # roster pages of 25 per company
  small_company_max: 8      # a roster smaller than this = a small company
  exclude: ['\bassistant\b', '\bformer\b', inside sales, marketing]
  personas:
    - name: sales_leader
      match: ['(vp|vice president|director|head).*\bsales\b']
      exclude: [operations]
    - name: owner
      match: ['\bowner\b', '\bpresident\b']
      only_small: true
```

| Key | Meaning |
|---|---|
| `per_company_cap` | most people kept per exhibitor (default 4) |
| `max_pages` | roster pages pulled per exhibitor (default 1). Raise for big companies. |
| `small_company_max` | companies whose roster is smaller than this count as small (default 0 = never) |
| `exclude` | regex patterns: a title matching any is never picked |
| `personas` | checked in order, first match wins; order is contact priority. Booth staff come before roster people of the same persona. |
| `personas[].match` / `exclude` | regex patterns (case-insensitive) the title must / must not match |
| `personas[].only_small` | use this persona only at small companies (the owner is the sales lead there) |

Patterns are Python regular expressions matched against the lower-cased title after shorthand is
expanded ("Sr." → senior, "Dir." → director, "Mgr" → manager, "&" → and). Quote patterns that
contain `\`, `?`, `:` or `#` with single quotes. Test a rule for free:

```bash
python -c "import yaml; from etp.people import classify; c = yaml.safe_load(open('config/event.yaml'))['people']; print(classify('Sr. Dir. of Sales', c))"
```

## `contacts`: emails (stage 60)

| Key | Meaning |
|---|---|
| `verifiers` | list, all must pass: `kitt` (passes on `valid`), `millionverifier` (passes on `ok`). Default `[kitt]`. Put the cheaper one first: the chain stops at the first failure. |
| `suppress` | domains or emails never to contact: customers, open deals, competitors, opt-outs |
| `suppress_file` | a CSV with `email`, `domain` or `website` columns, same purpose |

## `linkedin`: messages for people email can't reach (stage 96)

Optional. Setup in Outflo: [LINKEDIN.md](LINKEDIN.md).

| Key | Meaning |
|---|---|
| `note` | the connection request text |
| `followup` | optional: the message after they accept |
| `note_attending`, `followup_attending` | the same, for people whose company isn't exhibiting. Without `note_attending` they're left out |
| `note_limit` | longest note allowed (default 200, LinkedIn's limit on free accounts; 300 with Premium) |

Fields you can use: `{first_name}`, `{company}`, `{title}`, `{booth}`, `{what_they_sell}`, `{event}`.
Anyone missing a field you use, or whose note comes out too long, is left out and counted in the dry run.

## `replies`: answers from another tool (stage 97)

SmartLead and Outflo campaigns you pushed to are read automatically. For anything else:

```yaml
replies:
  file: replies.csv     # email or linkedin_url, status, and optionally text, date
```

Statuses: `positive`, `replied`, `accepted`, `negative`, `unsubscribed`, `bounced`, `sent`.

## `docket`: extras for the floor page (stage 98, all optional)

```yaml
docket:
  zones:
    - {name: West Hall, prefix: W}              # booths starting with W
    - {name: Main floor, from: 1000, to: 2999}  # or a number range
  plan: [Pick up badges before 8]
  notes:
    Acme Pumps: They just opened a Texas branch.
    Pat Doe: Knows our founder. Say hello first.
  events:
    - {day: 2027-04-13, start: "17:30", end: "19:00", title: Opening reception, host: Organisers, where: Terrace,
       booth: "", access: RSVP, why: Sales leads go, url: https://example.com}
```

| Key | Meaning |
|---|---|
| `zones` | tabs, first match wins. Without it booths are grouped by letter and thousand |
| `plan` | to-dos at the top. The strongest replies are added below them, up to 6 in total |
| `notes` | by company (shown on its card) or by person (replaces the suggested next step) |
| `events` | receptions, talks, demos. One with a `booth` also shows on that company's card. Quote times: `"17:30"` |
