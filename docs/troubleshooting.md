# Troubleshooting

Common issues and fixes.

## Setup issues

### "Apollo API key invalid"

- Double-check you copied the full key (no trailing/leading whitespace)
- Confirm you're on the Basic plan or higher — Free plan doesn't allow API access
- Test the key directly:
  ```bash
  curl -X POST "https://api.apollo.io/api/v1/mixed_people/api_search" \
    -H "x-api-key: YOUR_KEY" -H "Content-Type: application/json" \
    -d '{"q_organization_domains_list":["apollo.io"],"per_page":1}'
  ```
  Should return JSON with `people` array.

### "LeadMagic API key invalid"

- Confirm on Starter plan or higher
- Test:
  ```bash
  curl -X POST "https://api.leadmagic.io/v1/people/email-validation" \
    -H "X-API-Key: YOUR_KEY" -H "Content-Type: application/json" \
    -d '{"email":"test@example.com"}'
  ```

### "Firecrawl API key invalid"

- Free tier has 500 searches/month
- If you hit the limit, upgrade to Starter ($16/mo for 3K searches)

### "Gmail not connected"

- Open Claude Code → Settings → Connectors → Gmail
- Click Disconnect, then Connect again
- Make sure you allow BOTH read and compose scopes on the OAuth screen
- If OAuth loops forever, clear browser cookies for `accounts.google.com`

## Runtime issues

### "No CoStar alerts found"

Possible causes:
1. You don't actually get CoStar emails — check your inbox manually
2. Your CoStar alerts come from a different sender than `alerts.costar.com`
3. You already processed all this week's alerts — label `cre-processed` is applied
4. Your Gmail filter is auto-archiving CoStar emails before this runs

To check:
```
Search in Gmail: from:alerts.costar.com newer_than:7d
```

### "No drafts appearing in Gmail"

- Did you run with `mode=save`? Dry-run mode doesn't save.
- Check that Gmail is still connected (Claude settings)
- Look in Gmail Drafts folder specifically, not Inbox
- First save may take 30-60 seconds

### "Wrong people being contacted"

Common causes and fixes:

**Contact is in the wrong city (e.g., HQ instead of local office):**
- The agent filters by LA metro but can still catch people at multi-location companies
- Add the company to your do-not-email list in config:
  ```json
  "do_not_email": ["WrongCompany.com"]
  ```

**Contact has the wrong title (e.g., Compliance Officer instead of COO):**
- The agent's title filter rejects: intern, assistant, coordinator, accountant, compliance, insurance, legal counsel, paralegal, associate attorney
- If more titles are slipping through, edit `scripts/pipeline.py` line ~X to add them

**Contact's email bounces:**
- LeadMagic verification is ~90% accurate — 10% of valid-looking emails bounce
- This is industry standard for cold outreach
- Consider dropping low-confidence contacts (those sourced via pattern-guess only)

### "Drafts sound too generic / like AI"

- Add more voice samples to `voice-samples/` — at least 3, ideally 5
- Pick emails that got REPLIES (those are your best-performing voice)
- Remove generic samples (automated confirmations, etc.)

### "Agent took too long / timed out"

Typical runtime is 30-60 sec per vacancy. For 10 vacancies = 5-10 min.

If it's exceeding 20 minutes:
- Check API status pages (Apollo, LeadMagic, Firecrawl)
- Try fewer neighbors per vacancy (edit `MAX_CANDIDATES` in pipeline.py, default 15)

### "Getting 0 READY drafts this week"

Check the summary. Common causes:
- All 7 neighbors failed gate 2 (adjacency) — means they moved out of the building
- All failed gate 5 (email) — means tiny firms with no indexed staff
- Your target buildings are all retail (less public data for retail tenants)

Try:
- Dropping a CoStar tenant roster PDF into `buildings/` folder — bypasses web research
- Lowering the confidence threshold in config (default is conservative)

## Update issues

### "New version released — how do I update?"

1. Download the new release zip from [Releases](https://github.com/OpenlineSolutions/cre-vacancy-agent/releases)
2. Unzip it
3. Delete the old folder at `~/.claude/skills/cre-vacancy-agent/`
4. Drag the new folder in
5. Your config at `~/.cre-vacancy-agent/config.json` is preserved (outside the skill folder)

### "Config got wiped after update"

Config should live at `~/.cre-vacancy-agent/config.json`, NOT inside the skill folder. If you put it in the skill folder by mistake, updating the skill will overwrite it.

Fix: move config.json outside the skill folder, re-run setup.

## When all else fails

Contact Josh at Openline with:
- Your latest `cre-vacancy-agent` run output (copy from Claude)
- What you tried
- What happened vs what you expected
