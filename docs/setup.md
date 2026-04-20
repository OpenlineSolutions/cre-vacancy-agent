# Setup Walkthrough

First-time install. Budget 15 minutes.

## Checklist

- [ ] Claude Code installed and logged in
- [ ] `cre-vacancy-agent` folder dragged into `~/.claude/skills/`
- [ ] Credit card for API signups (Apollo + LeadMagic)
- [ ] Your Gmail login handy
- [ ] 2-3 of your past cold emails (optional but recommended)

## Step 1 — Get your API keys

Three services. Sign up for each, grab the API key, paste it into the wizard when prompted.

### Apollo.io (decision-maker lookup)

1. Go to [apollo.io](https://apollo.io) and sign up
2. Pick the **Basic plan** ($49/mo) — required for API access
3. Once logged in: Settings → Integrations → API
4. Click **Create API Key**
5. Copy the key (starts with random letters/numbers)

### LeadMagic (email verification)

1. Go to [leadmagic.io](https://leadmagic.io) and sign up
2. Pick the **Starter plan** ($49/mo)
3. Dashboard → API Keys → Create New
4. Copy the key

### Firecrawl (neighbor discovery)

1. Go to [firecrawl.dev](https://firecrawl.dev) and sign up
2. **Free tier works** — no credit card needed for the first 500 searches/mo
3. Dashboard → API Keys
4. Copy the key

## Step 2 — Connect Gmail in Claude

Claude has a native Gmail connector. You do this inside Claude Code, not in a browser:

1. Open Claude Code
2. Go to Settings → Connectors → Gmail
3. Click **Connect**
4. Browser opens — log in with Gmail, click **Allow** on the OAuth screen
5. Close the browser tab, return to Claude Code
6. Connector should show as "Connected"

## Step 3 — Run the setup wizard

In Claude Code, type:

```
/cre-vacancy-agent setup
```

The wizard will prompt you for:

**Firm details (for CAN-SPAM compliance — legally required in every cold email):**
- Firm name (e.g., "Irvine Company", "CBRE", "your brokerage")
- Office phone (e.g., "(310) 555-1212")
- Physical mailing address (must be a real address — PO Box is fine)
- Your name (how you want to sign emails)

**Submarket:**
- Short label for your territory (e.g., "Beverly Hills / West LA", "Downtown LA", "Century City")
- This goes in your email opener ("I handle office tenant rep in [submarket]")

**Voice samples (optional but recommended):**
- Drop 2-3 of your past cold emails as `.txt` or `.eml` files into:
  `~/.claude/skills/cre-vacancy-agent/voice-samples/`
- Pick emails that got replies — those are your best voice samples
- The agent matches your tone and phrasing

**API keys:**
- Paste each of the three keys when prompted

The wizard writes everything to `~/.cre-vacancy-agent/config.json` (outside the skill folder so it survives updates).

## Step 4 — Test run

The wizard ends with a test run on a sample vacancy. You'll see 3-5 drafts in your Claude output. Review them — if they look like emails you'd send, you're ready.

If they don't:
- Drafts too stiff? Add more voice samples.
- Wrong people being contacted? Check the troubleshooting doc.
- No drafts generated? The sample vacancy may not have enough public data — try your own CoStar email.

## Step 5 — First live run

Type:

```
/cre-vacancy-agent
```

This runs in **dry-run mode by default** — it fetches your Gmail, researches, drafts, but doesn't save anything to Gmail.

Review the drafts in Claude's output. If they look good:

```
/cre-vacancy-agent mode=save
```

Save mode creates actual Gmail drafts. Open your Gmail Drafts folder — they should appear within ~30 seconds.

## Step 6 — Schedule Monday 7am

Once 2-3 dry runs go well:

```
/schedule "cre-vacancy-agent mode=save" monday 7am
```

This creates a scheduled task that runs every Monday at 7am. Drafts will appear in your Gmail by 7:15am Monday morning.

To change or remove:

```
/schedule list
/schedule remove cre-vacancy-agent
```

## Troubleshooting

See [troubleshooting.md](troubleshooting.md).

Common first-run issues:
- "Gmail not connected" → Step 2 above, re-run OAuth
- "API key invalid" → double-check you copied the whole key (no trailing spaces)
- "No CoStar alerts found" → do you actually receive CoStar emails? Check your inbox filter.
- "Drafts folder empty" → you ran in dry_run mode. Re-run with `mode=save`.

## You're done

From now on, every Monday morning you'll have 5-10 researched, personalized drafts waiting in your Drafts folder. Review, hit send, book meetings.

Total weekly time: ~15 minutes for you to review and send.
