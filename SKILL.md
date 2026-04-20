---
name: cre-vacancy-agent
description: |
  Weekly commercial real estate cold-outreach pipeline. Scans Gmail for recent
  CoStar vacancy alerts, identifies neighboring tenants at each building, enriches
  decision-maker contacts via Apollo and LeadMagic, drafts personalized cold emails
  in the broker's voice, and saves them to Gmail Drafts for Monday morning review.

  Use when asked to "run cre outreach", "run weekly drafts", "cre vacancy agent",
  "vacancy outreach", "cold email drafts", or as a scheduled Monday 7am task.
allowed-tools:
  - Read
  - Write
  - Grep
  - Glob
  - Bash
  - WebSearch
  - WebFetch
---

# CRE Vacancy Agent

Monday morning pipeline: CoStar vacancy alerts → neighbor research → decision-maker enrichment → personalized drafts in Gmail Drafts folder.

## Trigger phrases

- "run cre outreach"
- "cre vacancy agent"
- "run weekly drafts"
- "vacancy outreach"
- "cold email drafts"
- "/cre-vacancy-agent"

## Setup (first-time only)

If `~/.cre-vacancy-agent/config.json` does not exist, run the setup wizard. See `docs/setup.md`.

The wizard collects:
1. Apollo API key (apollo.io — Basic plan $49/mo minimum)
2. LeadMagic API key (leadmagic.io — $49/mo starter)
3. Firecrawl API key (firecrawl.dev — free tier works for starters)
4. Firm name, phone, physical mailing address (CAN-SPAM requires these)
5. Submarket label (e.g., "Beverly Hills / West LA")
6. 2-3 past cold emails dropped in `voice-samples/` (optional but improves voice match)

Writes config to `~/.cre-vacancy-agent/config.json`.

## Modes

Parse `mode=<value>` from invocation args. Default: `dry_run`.

| Mode | What it does |
|---|---|
| `dry_run` (default) | Fetches, parses, enriches, drafts. Prints drafts as markdown in response. Does NOT create Gmail drafts. |
| `save` | Same as dry_run PLUS creates Gmail drafts. |
| `test` | Runs on a single sample vacancy (no Gmail needed). Used by `/cre-test-run`. |

Always announce the mode at the top of your response.

## Inputs

| Input | Source |
|---|---|
| Config | `~/.cre-vacancy-agent/config.json` |
| Voice template | `voice-samples/broker-template.md` |
| Past emails (optional) | Any `.txt` or `.eml` in `voice-samples/` |
| Gmail | Claude's Gmail MCP connector (OAuth'd to broker's account) |
| Today's date | `date +%Y-%m-%d` |

## Execution steps

### Step 1 — Load config

Read `~/.cre-vacancy-agent/config.json`. If missing, invoke the setup wizard before proceeding.

Validate required fields: `apollo_api_key`, `leadmagic_api_key`, `firecrawl_api_key`, `firm_name`, `firm_phone`, `firm_address`, `submarket`.

If any are placeholder values (e.g. `[your firm]`), halt and prompt to re-run setup.

### Step 2 — Fetch CoStar alerts from Gmail

Use Gmail MCP to search:

```
from:alerts.costar.com OR subject:"CoStar Daily Alert" newer_than:7d -label:cre-processed
```

For each thread returned, extract the plaintext body. Skip threads already labeled `cre-processed` (these are handled in save mode after successful drafting).

**Empty cases (never fail silently):**
- 0 threads → "Quiet week, no CoStar alerts." Exit clean.
- All threads already processed → "All recent alerts already processed." Exit clean.

### Step 3 — Parse each vacancy

For each CoStar email body, extract:
- Building address
- Building name
- Floor (ordinal → integer, e.g., "4th" → 4)
- Suite number (if present; may be null for retail)
- Square footage
- Use type (Office / Retail / Office/Medical / Industrial)
- Rent string
- Listing broker

CoStar email structure is documented inline — see `docs/costar-email-format.md` for edge cases (forwarded emails, multiple vacancies, smart punctuation U+FF65).

### Step 4 — Discover neighbors

For each vacancy, run the neighbor-discovery pipeline. Use `scripts/pipeline.py` via Bash.

The pipeline:
1. Builds target suite numbers (floor-1, floor, floor+1 × step-10 across full range)
2. Runs Firecrawl `/search` for each candidate suite (`"[address]" "Suite [N]"`)
3. Extracts tenant candidates via tight co-location regex
4. Applies anti-collision check (exact street number + zip)
5. Filters out brokerage property listings (`/listing/`, `/property/`, `/for-lease/` URLs)
6. Returns 5-15 neighbor candidates per vacancy

### Step 5 — Enrich contacts

For each neighbor, run the 5-gate verification:

**Gate 1 — Right company.** Domain resolves to the company (not a brokerage listing page).
**Gate 2 — Adjacent.** Verified at the building address + suite via LeadMagic email-validation or website scrape.
**Gate 3 — LA city.** Person is in LA metro (filters out "Willdan CEO in Anaheim" class of bugs).
**Gate 4 — Right title.** Leadership or operations title. Hard-rejects: compliance, insurance, paralegal, accountant, associate attorney, coordinator, intern, etc.
**Gate 5 — Reachable.** Verified email via waterfall: Apollo → LeadMagic Email Finder → pattern validation (with per-domain seed caching).

**Candidate sources in priority order:**
1. Apollo people search with leadership titles + LA location filter
2. Apollo with no title restriction (catches senior unlisted owners at small firms)
3. Firm-namesake lookup (for "Law/PC/PLLC/LLP" firms, try the person named in firm)
4. Web research for founders (regex-extract from search snippets)
5. LeadMagic Employee Finder as last resort

Only candidates passing all 5 gates become READY. 3-4 gate passes = REVIEW (shown to user but not sent). Anything less = FAIL.

### Step 6 — Draft emails

For each READY candidate, fill the voice template:

```
Hey [First],

[Broker] with [Firm]. I handle office tenant representation in [submarket], and while
we have not had the chance to connect, I wanted to reach out with something timely.

The suite [adjacency phrase] at [Building] just hit the market, [SF] RSF. My team
has worked with a few other groups in and around your building, and figured this
was worth passing along.

If you have any needs for expansion or restructuring your layout, this could be a
unique opportunity to leverage.

If valuable to you, I would be happy to set up a quick 15 minute call or meeting,
or send over additional info on where your building is currently executing lease deals.

Best,
[Broker]
[Firm]
[Firm phone]
[Firm address]

Reply 'unsubscribe' to opt out.
```

**Adjacency phrase mapping** (from the neighbor's POV, describing where the vacancy is):
- Neighbor next door → "right next to yours"
- Neighbor same floor → "on the same floor as yours"
- Neighbor floor below → "on the floor right above yours" (the vacancy is above them)
- Neighbor floor above → "on the floor right below yours"

### Step 7 — Output

**Dry-run mode:** Print all drafts as markdown in the response. Group by vacancy. Show READY, REVIEW, and FAIL sections.

**Save mode:** Use Gmail MCP `create_draft` for each READY draft. Apply `cre-processed` label to source Gmail threads. Report: "N drafts saved to your Drafts folder. Review and send Monday morning."

### Step 8 — Summary report

```
MODE: [dry_run | save]
ALERTS PROCESSED: [n]
BUILDINGS: [n]
VACANCIES: [n]

CONTACTS FOUND:
  READY (all 5 gates): [n]
  REVIEW (3-4 gates): [n]
  FAIL: [n]

COST ESTIMATE: ~$[X] in API calls
```

## Rate limits and costs

Per vacancy, typical run:
- Firecrawl: ~30 searches (well within free tier)
- Apollo: ~10-15 enriches (pennies on Basic plan)
- LeadMagic: ~5-10 validations + finder calls
- **Total: ~$0.50 per vacancy**

For 10 vacancies/week: **~$5/week, ~$20/month.**

## Scheduling Monday 7am runs

Do NOT set the schedule inside this skill. Once dry-run has passed 2-3 times with acceptable output, set up the cron via Claude's scheduled-tasks MCP:

```
/schedule cre-vacancy-agent mode=save weekly monday 7am
```

## Known unknowns

1. **Gmail OAuth** — broker must connect Gmail via Claude's connector UI before first run
2. **CoStar tenant rosters** (optional) — if broker has exported tenant lists to PDFs, drop them in `buildings/` folder. Pipeline will prefer roster data over web research (95% accuracy vs 40-60%).
3. **Voice samples** — 2-3 past cold emails in `voice-samples/` improves tone match

## What this skill does NOT do

- Does not send emails (drafts only — human in loop)
- Does not scrape CoStar directly (their ToS prohibits; only email ingestion)
- Does not handle replies / follow-ups (separate workflow)
- Does not guarantee 100% email deliverability (80-95% typical — bounces will happen)

## Failure modes

| Failure | Mitigation |
|---|---|
| Gmail OAuth expired | Halt with "reconnect Gmail in Claude settings" message |
| API rate limit hit | Retry with exponential backoff; report in summary |
| CoStar email format changed | Fall back to LLM parse; flag in warnings |
| 0 READY drafts in a week | Still successful — report + exit clean |
| Config file missing fields | Halt, re-run setup wizard |

## See also

- `docs/setup.md` — first-time install walkthrough
- `docs/troubleshooting.md` — common issues and fixes
- `docs/how-it-works.md` — pipeline architecture explained
- `scripts/pipeline.py` — enrichment engine (Python, called via Bash)
- `voice-samples/broker-template.md` — email template + voice notes
