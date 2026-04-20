# CRE Vacancy Agent

Weekly cold-outreach pipeline for commercial real estate brokers. Turns CoStar vacancy alerts into personalized, researched, ready-to-send emails in your Gmail Drafts folder.

Built for LA-based tenant representation brokers. Generalizes to any US market.

## What it does

Every Monday morning (or on-demand), this agent:

1. **Reads your Gmail** for the last 7 days of CoStar vacancy alerts
2. **Identifies neighboring tenants** at each building using reverse-suite lookup
3. **Finds decision-makers** (Office Managers, COOs, Firm Admins, Founders) via Apollo + LeadMagic
4. **Verifies each contact** against 5 quality gates (right company, at building, in LA, right title, reachable email)
5. **Drafts emails in your voice** using your past-email samples as tone reference
6. **Saves to Gmail Drafts** for you to review and send with one click

You open Gmail Monday morning, skim 5-10 pre-researched drafts, hit send. That's it.

## Install (15 minutes)

### Step 1 — Download the agent

Download the latest release zip from the [Releases page](https://github.com/OpenlineSolutions/cre-vacancy-agent/releases).

Unzip it. You should see a folder called `cre-vacancy-agent`.

### Step 2 — Drop into Claude skills folder

Drag the `cre-vacancy-agent` folder into:

```
~/.claude/skills/
```

On Mac, press `Cmd + Shift + G` in Finder and paste that path. Drag the folder in.

### Step 3 — Run setup wizard

Open Claude Code. Type:

```
/cre-vacancy-agent setup
```

The wizard walks you through:
- Getting your Apollo, LeadMagic, and Firecrawl API keys (with direct links)
- Connecting your Gmail (one-click OAuth via Claude)
- Entering your firm name, phone, and mailing address
- Dropping 2-3 past cold emails in the `voice-samples/` folder
- Running a test on a sample vacancy
- Scheduling Monday 7am auto-runs

Full walkthrough: [docs/setup.md](docs/setup.md)

### Step 4 — First run

After setup completes, type:

```
/cre-vacancy-agent
```

The agent scans your Gmail for recent CoStar alerts, researches neighbors, drafts emails, and drops them in your Drafts folder. Review and send from Gmail normally.

## Cost

| Service | Plan | Cost |
|---|---|---|
| Apollo.io | Basic | $49/mo |
| LeadMagic | Starter | $49/mo |
| Firecrawl | Free tier | $0 |
| Claude Pro | Pro | $20/mo |
| **Total** | | **~$120/mo** |

One closed tenant-rep deal typically pays this back 100-200x.

## How it works

See [docs/how-it-works.md](docs/how-it-works.md) for the full pipeline architecture.

Short version: reverse-suite search on Firecrawl → Apollo people search → 5-gate verification → Kurt's voice template → Gmail Drafts.

## Updates

Check [Releases](https://github.com/OpenlineSolutions/cre-vacancy-agent/releases) for new versions. Each release includes:
- Changelog of what changed
- Download link for the new zip
- Upgrade instructions (usually: unzip and replace folder)

## Support

Something not working?

1. Check [docs/troubleshooting.md](docs/troubleshooting.md)
2. Try `/cre-vacancy-agent help` in Claude
3. Contact Josh at Openline

## What it does NOT do

- Does not send emails (drafts only — you review and send)
- Does not scrape CoStar directly (uses your email alerts — legal and sanctioned)
- Does not handle replies or follow-up sequences (coming in v2)
- Does not guarantee every email lands in inbox (~80-95% typical delivery)

## License

Private. Distributed to Openline clients only. Do not share.
