# How It Works

Plain-language explanation of the pipeline. Useful for understanding what the agent is doing and why.

## The problem

You're a CRE broker. Every day you get CoStar vacancy alerts — spaces coming onto the market in buildings you care about. The best way to fill them: pitch the tenants in the SAME building on expanding into the adjacent space.

Manually, this takes 30-60 minutes per vacancy. Look up the building, figure out who the neighbors are, find their decision-makers, find their emails, write personalized emails for each. For 10 vacancies a week, that's a full workday of research you don't have time for.

This agent does it for you automatically.

## The pipeline

### Step 1: Read your Gmail

Uses Claude's Gmail connector to find CoStar alerts from the last 7 days. Extracts the plaintext body of each email.

### Step 2: Parse each vacancy

Pulls structured data from the CoStar email:
- Building address and name
- Floor and suite number
- Square footage
- Use type (office / retail / medical / industrial)
- Rent
- Listing broker

### Step 3: Find neighbors via reverse-suite lookup

Most people would approach this backwards: "find all tenants at this building." That fails because building-level tenant directories are sparse on the web.

Instead: we figure out the building's suite numbering pattern (step-10? step-100? letter suffixes?), then search Google for specific suite numbers:

```
"9350 Wilshire" "Suite 402"
"9350 Wilshire" "Suite 410"
"9350 Wilshire" "Suite 420"
...
```

Google has much better indexing on specific suite+address combinations — company LinkedIn pages, Google Business Profiles, legal directories, press releases, etc., all mention full addresses with suites.

We run this sweep for the vacant floor and 1-2 floors above and below. Each hit produces a candidate neighbor.

### Step 4: Five-gate verification

Not every candidate is a real send. We filter through 5 gates:

**Gate 1 — Right company.** The URL we found points to a real company (not a brokerage listing page for the suite).

**Gate 2 — Adjacent to vacancy.** Confirmed via one of:
- LeadMagic's email-validation API returns the company's verified primary address
- The company's own website lists this address + suite
- If neither matches, we reject — they may have moved out

This catches a common failure mode: outdated directory listings showing a tenant who left months ago.

**Gate 3 — Person in LA.** Apollo returns the contact's city. If they're in Anaheim or NYC (common for satellite-office CEOs), we reject. You don't want to pitch the CEO about a space he's never been to.

**Gate 4 — Right title.** We target:
- Office Managers / Firm Administrators
- COOs / Directors of Operations
- Founders / Presidents / Managing Partners
- Practice Managers (medical)

We reject:
- Anyone junior (interns, assistants, coordinators, associate attorneys)
- Functional roles that don't make lease decisions (compliance officers, accountants, paralegals)

This is where Brandon's ARKA example matters — the Asset Manager at a real estate firm is NOT the right person. The firm's President is.

**Gate 5 — Reachable email.** Runs through a waterfall:
1. Apollo returned verified email (best)
2. LeadMagic email-finder by name + domain
3. Seed pattern: if one email at the company is already verified, apply that pattern to new candidates
4. Pattern guessing: `first.last@`, `flast@`, `first@` — each validated before use

Only emails confirmed valid by LeadMagic count.

### Step 5: Contact discovery paths

Finding the right person varies by company size:

**Path A — Apollo with leadership titles + LA location filter.** Primary path. Works for most companies with 10+ employees indexed.

**Path B — Apollo with any title, LA location filter.** Fallback when path A misses. Catches senior unlisted owners at small firms (titles sometimes blank in Apollo).

**Path C — Firm-namesake lookup.** For firms literally named after a person (Don Dennis Law, Gutman Law), try enriching the namesake. Works 80%+ of the time.

**Path D — Web research for founders.** Google search for "[Company] founder" or "[Company] CEO", extract names from snippets. Validate via Apollo.

**Path E — LeadMagic Employee Finder.** Last resort for companies Apollo doesn't cover.

### Step 6: Email drafting

Uses your template from `voice-samples/broker-template.md`. The default template is a clean structural framework.

If you've added 2-3 real emails to `voice-samples/`, the agent reads those to match your tone, phrasing, and sign-off style. This is the difference between "generic AI draft" and "sounds like you wrote it."

Key drafting behaviors:
- Adjacency phrase is flipped to the recipient's POV (if the vacancy is on the floor below theirs, the email says "the suite on the floor right below yours")
- Size formatted with comma separator (5,301 not 5301)
- Building name used if present, else street address
- CAN-SPAM signature block auto-appended

### Step 7: Save to Gmail Drafts

In save mode, uses Gmail MCP's `create_draft` to save each draft in your account. The subject line follows a simple pattern ("Space just opened up at [Building]") — customizable in the SKILL.md.

Drafts are labeled internally so the agent doesn't re-process the same CoStar email next week.

## What's NOT in the pipeline (intentionally)

- **No auto-send.** You always review and send manually. This is a feature, not a limitation — one bad draft reaching a target destroys your reputation.
- **No reply handling.** If someone replies to your outreach, you handle it like any normal email. A future version may draft response suggestions.
- **No follow-up sequences.** One email per contact per 90 days (deduplicated). Sequencing is a v2 feature.
- **No CoStar scraping.** We only read what you've already legally received in email.

## Cost per run

Typical weekly run (10 vacancies):
- Firecrawl: ~300 searches = free tier
- Apollo: ~100 enriches = rounding error on Basic plan
- LeadMagic: ~50 validations = rounding error on Starter plan

**Real marginal cost: ~$0 per run after fixed subscription costs.**

## Speed

- Per vacancy: 30-60 seconds
- 10 vacancies: 5-10 minutes

Comfortably runs in under 15 minutes for a typical Monday 7am batch.

## Accuracy expectations

Based on live testing:
- **~1-3 READY drafts per vacancy** (passing all 5 gates)
- **~2-4 REVIEW candidates per vacancy** (3-4 gates passed, shown but not auto-sent)
- **4-6 FAIL per vacancy** (tiny firms, person brands, not-at-building)

For 10 vacancies/week:
- **10-30 solid drafts ready to send**
- At 1-3% cold reply rate → 1-10 replies/month
- At 30-50% reply-to-meeting conversion → 1-5 meetings/month

One closed tenant-rep deal per quarter pays for the whole system many times over.

## Making it better over time

The agent learns nothing automatically. Improvements come from:

1. **Adding more voice samples** — more past emails = better tone match
2. **Building the do-not-email list** — contacts/companies to skip
3. **Adding target buildings** — manually specify buildings you want watched
4. **Dropping CoStar tenant rosters** (PDFs) into `buildings/` folder — gold-standard data, bypasses web research for 95% accuracy

Changes to the pipeline logic itself ship via version updates from Openline.
