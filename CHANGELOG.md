# Changelog

## [1.0.0] — 2026-04-19

Initial release.

### Features
- Gmail ingestion of CoStar Daily Alert emails (last 7 days)
- Neighbor discovery via reverse-suite Firecrawl search
- 5-gate candidate verification (company, adjacency, LA city, title, reachable email)
- Multi-source contact enrichment (Apollo leadership → Apollo any-title → firm-namesake → web research → LeadMagic employees)
- Email waterfall with per-domain seed pattern caching
- Anti-collision address matching (word-boundary street number + optional ZIP check)
- Real-estate-listing URL filtering
- Tiered source scoring helper (T1 auth / T2 strong / T3 cap+1 / T4 cap+0.5)
- Hard-reject non-stakeholder titles (compliance, insurance, paralegal, etc.)
- Voice-matched email drafting with template + past-email samples
- Gmail draft creation in save mode (dry-run default)
- CAN-SPAM signature block with firm details

### Limitations
- No auto-send — human-in-loop required
- No reply handling or follow-up sequences
- CoStar data only via email (no direct scraping per ToS)
- ~80-95% email deliverability typical for cold outreach
