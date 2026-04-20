#!/usr/bin/env python3
"""Kurt CRE outreach pipeline — single-file production runner.

Given a vacancy (address, floor, suite, sqft), produces:
  - Ranked list of 5-15 neighboring tenants (same floor / above / below)
  - For each: top 1-3 contacts with verified emails
  - Pre-drafted outreach emails in Kurt's voice
  - Sortable HTML sheet for Kurt to review and hit send

Reads input from vacancy.json. Writes output to output.html + output.json.

Lessons encoded (don't regress):
  - Firecrawl on LoopNet = login wall. Use Google search (Firecrawl /search).
  - "9350 Wilshire" + "Suite X00" = cheapest way to find neighbors.
  - LM email-validation returns company address = free adjacency verification.
  - "Asset Manager" at an RE firm is a FUNCTIONAL role, not a decision maker.
  - Always use Apollo's LA location filter (Barry Alexander was in NY).
  - Hyphenated email pattern (first-last@domain) is common (Seljuk Kardan case).
  - Tight co-location regex (suite within 80 chars of "9350 Wilshire") avoids
    false positives from other addresses in the same result snippet.
"""
import os, re, json, time, requests, html
from pathlib import Path
from collections import defaultdict

FC = os.environ["FIRECRAWL_API_KEY"]
APOLLO = os.environ["APOLLO_API_KEY"]
LM = os.environ["LEADMAGIC_API_KEY"]
BASE = Path("/Users/joshlavin/Documents/Claude/.tmp/kurt-test")

# ============ API HELPERS ============
def fc_search(q, n=5):
    try:
        r = requests.post("https://api.firecrawl.dev/v1/search",
            headers={"Authorization": f"Bearer {FC}"}, json={"query": q, "limit": n}, timeout=30)
        return r.json().get("data", [])
    except Exception: return []

def fc_scrape(url):
    try:
        r = requests.post("https://api.firecrawl.dev/v1/scrape",
            headers={"Authorization": f"Bearer {FC}"},
            json={"url": url, "formats": ["markdown"], "onlyMainContent": True}, timeout=45)
        return r.json().get("data", {}).get("markdown", "")
    except Exception: return ""

# Real-estate-listing URL filter. These are brokerage property representation,
# not the firm's own office address. Example: "thebeverlyhillsestates.com/listing/9350-wilshire"
# means they listed that property, not that they occupy it.
LISTING_URL_PATTERNS = [
    "/listing/", "/listings/", "/property/", "/properties/",
    "/for-lease/", "/for-sale/", "/comp/", "/comps/",
    "/space/", "/spaces/", "/rentals/",
]
def is_listing_url(url):
    if not url: return False
    u = url.lower()
    return any(p in u for p in LISTING_URL_PATTERNS)

# Source-tier scoring (Brandon's insight): prevents "5 aggregators echo same stale scrape = false high score"
TIER_1_HOSTS = ["sec.gov", "bizfileonline.sos.ca.gov"]  # gov registries = authoritative
TIER_2_HOSTS_FRAGMENTS = ["linkedin.com/company", "linkedin.com/in", "brookfield", "hudsonpacific", "hines.com"]
TIER_3_HOSTS = ["google.com/maps", "bing.com/maps"]
TIER_4_HOSTS = ["yelp.com","bbb.org","zoominfo.com","rocketreach.co","contactout","leadiq","buzzfile","yellowpages","birdeye","crunchbase"]

def score_source(url, is_own_site=False):
    """Return (tier, points) for a URL. Called during candidate evaluation."""
    if not url: return (0, 0)
    u = url.lower()
    if is_own_site: return (1, 3)  # company's own website = Tier 1
    if any(h in u for h in TIER_1_HOSTS): return (1, 3)
    if any(h in u for h in TIER_2_HOSTS_FRAGMENTS): return (2, 2)
    if any(h in u for h in TIER_3_HOSTS): return (3, 1)
    if any(h in u for h in TIER_4_HOSTS): return (4, 0.5)
    return (0, 0)

def apollo_search(domain, titles, locations, n=5):
    try:
        r = requests.post("https://api.apollo.io/api/v1/mixed_people/api_search",
            headers={"x-api-key": APOLLO}, json={
                "q_organization_domains_list":[domain],
                "person_titles": titles, "person_locations": locations, "per_page": n,
            }, timeout=20)
        return r.json().get("people", [])
    except Exception: return []

def apollo_enrich(pid=None, first=None, last=None, domain=None):
    body = {"id": pid} if pid else {"first_name": first, "last_name": last, "domain": domain}
    try:
        r = requests.post("https://api.apollo.io/api/v1/people/match",
            headers={"x-api-key": APOLLO}, json=body, timeout=20)
        return r.json().get("person", {})
    except Exception: return {}

def lm_validate(email):
    try:
        r = requests.post("https://api.leadmagic.io/v1/people/email-validation",
            headers={"X-API-Key": LM}, json={"email": email}, timeout=20)
        return r.json()
    except Exception: return {}

def lm_email_find(first, last, domain):
    try:
        r = requests.post("https://api.leadmagic.io/v1/people/email-finder",
            headers={"X-API-Key": LM}, json={"first_name": first, "last_name": last, "domain": domain}, timeout=20)
        return r.json()
    except Exception: return {}

def lm_employees(domain):
    try:
        r = requests.post("https://api.leadmagic.io/v1/people/employee-finder",
            headers={"X-API-Key": LM}, json={"company_domain": domain}, timeout=20)
        return r.json().get("data", [])
    except Exception: return []

# ============ STEP 1: DISCOVERY ============
def discover_neighbors(v):
    """Return list of tenant candidates on floors: same, above, below."""
    addr = v["short_address"]  # e.g. "9350 Wilshire"
    floor = v["floor"]
    suite = v["suite"]
    target_floors = [floor - 1, floor, floor + 1]
    city = v.get("city", "")

    queries = [
        f'"{addr}" Suite {city}',
        f'"{addr}" tenants',
        f'"{addr}" LinkedIn',
        f'site:linkedin.com "{addr}"',
        f'site:yelp.com "{addr}"',
    ]
    for f in target_floors:
        for s in [f*100 + i for i in (0, 10, 20, 30, 50)]:
            if s == suite: continue
            queries.append(f'"{addr}" "Suite {s}"')

    results = []
    seen = set()
    for q in queries:
        for r in fc_search(q, 5):
            if r.get("url") not in seen:
                results.append(r); seen.add(r["url"])
        time.sleep(0.15)

    # Extract tenants via tight co-location regex
    prefix = re.escape(addr.split()[0]) + r"\s*" + re.escape(addr.split(None, 1)[1] if len(addr.split()) > 1 else "")
    pattern = re.compile(
        rf"{prefix}[^.]{{0,80}}?(?:[Ss]uite|[Ss]te\.?|#)\s*(\d{{3,4}})", re.I)
    junk = ["governmentattic","tripod.com","law.com/listing","talentandskills","cpuc.ca.gov","wikipedia","reddit"]

    candidates = {}
    for r in results:
        url = r.get("url", "")
        if any(j in url.lower() for j in junk): continue
        blob = f"{r.get('title','')} {r.get('description','') or ''}"
        for s in pattern.findall(blob):
            try: sn = int(s)
            except ValueError: continue
            if sn == suite: continue
            f = sn // 100
            if f not in target_floors: continue
            company = re.split(r"\s+[-–|•]\s+|\s+\|\s+", r.get("title", ""))[0].strip()
            company = re.sub(r"\s*\([^)]*\)\s*$", "", company)[:100]
            if len(company) < 3: continue
            rel = "same floor" if f == floor else ("floor above" if f > floor else "floor below")
            # Dedupe: prefer LinkedIn > company page > ZoomInfo > other
            score = 3 if "linkedin.com/company" in url else (2 if any(x in url.lower() for x in [".com/contact", ".com/about", "zoominfo"]) else 1)
            k = sn
            if k not in candidates or candidates[k]["score"] < score:
                candidates[k] = {
                    "company": company, "suite": sn, "floor": f,
                    "relation": rel, "url": url, "score": score,
                    "desc": (r.get("description", "") or "")[:200],
                }
    return sorted(candidates.values(), key=lambda x: (abs(x["floor"] - floor), x["suite"]))

# ============ STEP 2: RESOLVE DOMAIN ============
def resolve_domain(company, hint_url):
    """Extract domain from discovery URL or search it."""
    if hint_url:
        m = re.match(r"https?://(?:www\.)?([^/]+)", hint_url)
        if m and not any(x in m.group(1) for x in ["linkedin.com","zoominfo.com","rocketreach.co","yelp.com","facebook.com","eileenkoch.com","law.com","plainsite.org"]):
            return m.group(1)
    # Search for company homepage
    for r in fc_search(f'"{company}" official website', 3):
        url = r.get("url", "")
        m = re.match(r"https?://(?:www\.)?([^/]+)", url)
        if m and not any(x in m.group(1) for x in ["linkedin","zoominfo","rocketreach","yelp","facebook"]):
            return m.group(1)
    return None

# ============ STEP 3: ADJACENCY VERIFICATION ============
def _addr_matches(needle, haystack, expected_zip=None):
    """Lenient address match with anti-collision guard.
    Catches "800 W 6th" ↔ "800 West 6th Street". Rejects "11601 Wilshire" when
    looking for "9350 Wilshire" — street number must match exactly."""
    if not haystack: return False
    h = haystack.lower()
    parts = needle.lower().split()
    if not parts: return False
    num = parts[0]
    # CRITICAL: street number must appear as a whole word, not a substring
    # ("800" shouldn't match "11800" or "8001"). Look for word-boundary match.
    if not re.search(rf"(?<!\d){re.escape(num)}(?!\d)", h):
        return False
    rest = parts[1:]
    matches = 0
    for w in rest:
        w_norm = w.replace(".","").lower()
        if w_norm in h: matches += 1
        expansions = {"w":"west","e":"east","n":"north","s":"south","st":"street","blvd":"boulevard","ave":"avenue","rd":"road","dr":"drive"}
        if w_norm in expansions and expansions[w_norm] in h: matches += 1
        reverse = {v:k for k,v in expansions.items()}
        if w_norm in reverse and reverse[w_norm] in h: matches += 1
    if matches < max(1, len(rest) - 1):
        return False
    # Optional zip check — if provided and present in haystack, must match
    if expected_zip:
        other_zips = re.findall(r"\b\d{5}\b", h)
        if other_zips and expected_zip not in other_zips:
            return False
    return True

def verify_adjacency(domain, addr, suite, building):
    # Step 1: LM email-validation returns company's primary address
    v = lm_validate(f"info@{domain}")
    loc = v.get("company_location") or {}
    primary = (loc.get("street_address") or "").lower()
    if _addr_matches(addr, primary):
        return ("lm_verified", primary)
    # Step 2: scrape the website for address + suite (works when LM has no data)
    # Also try root URL in case contact pages aren't indexed
    for path in ["/contact","/contact-us","/locations","/offices","/about","/"]:
        md = fc_scrape(f"https://{domain}{path}")
        if not md: continue
        ml = md.lower()
        if _addr_matches(addr, ml):
            if any(p in ml for p in [f"suite {suite}", f"ste {suite}", f"#{suite}", f"suite: {suite}"]):
                return ("site_verified", f"{domain}{path}")
            return ("building_only", f"{domain}{path}")
    return ("no_match", primary or "n/a")

# ============ STEP 4: FIND CANDIDATES (3 per company) ============
LEADERSHIP_TITLES = [
    "president","founder","ceo","chief executive","chief operating","coo",
    "managing partner","managing director","principal","owner",
    "office manager","firm administrator","practice manager","practice administrator",
    "director of operations","head of operations","chief of staff",
]
LEADERSHIP_WORDS = ["founder","president","principal","managing","ceo","owner","chief","director of operations","head of operations","office manager","firm administrator","practice manager"]

LA_FILTER = ["Los Angeles, California","Beverly Hills, California","Santa Monica, California","West Hollywood, California","Century City, California"]

def is_leadership(title):
    if not title: return False
    return any(w in title.lower() for w in LEADERSHIP_WORDS)

# Per-company email pattern cache. When one email at ACME is verified, extract
# the pattern and apply to other candidates at the same company.
_EMAIL_PATTERN_CACHE = {}  # domain -> pattern template e.g. "{first}.{last}"

def _extract_pattern(email, first, last):
    """Given a verified email + known names, reverse-engineer the local-part pattern."""
    if not email or "@" not in email: return None
    local = email.split("@")[0].lower()
    f, l = first.lower().strip(), last.lower().strip()
    if not f or not l: return None
    fi, li = f[0], l[0]
    # Try patterns from most specific to least
    candidates = [
        ("{first}.{last}", f"{f}.{l}"),
        ("{first}-{last}", f"{f}-{l}"),
        ("{first}_{last}", f"{f}_{l}"),
        ("{f}{last}", f"{fi}{l}"),
        ("{first}{last}", f"{f}{l}"),
        ("{first}", f),
        ("{last}{f}", f"{l}{fi}"),
        ("{f}.{last}", f"{fi}.{l}"),
    ]
    matches = [tpl for tpl, rendered in candidates if local == rendered]
    # Only return pattern if exactly one match (no ambiguity)
    return matches[0] if len(matches) == 1 else None

def _apply_pattern(pattern, first, last, domain):
    f, l = first.lower().strip(), last.lower().strip()
    fi = f[0] if f else ""
    local = pattern.format(first=f, last=l, f=fi)
    return f"{local}@{domain}"

def find_email(first, last, domain, apollo_email=None):
    # Priority 1: Apollo returned a verified email directly
    if apollo_email:
        # Cache pattern for future candidates at same domain
        pat = _extract_pattern(apollo_email, first, last)
        if pat: _EMAIL_PATTERN_CACHE[domain] = pat
        return (apollo_email, "apollo_verified")
    # Priority 2: LeadMagic finder
    lm = lm_email_find(first, last, domain)
    if lm.get("status") == "valid" and lm.get("email"):
        pat = _extract_pattern(lm["email"], first, last)
        if pat: _EMAIL_PATTERN_CACHE[domain] = pat
        return (lm["email"], "lm_finder")
    # Priority 3: apply cached pattern from previous verified email at this domain
    if domain in _EMAIL_PATTERN_CACHE:
        candidate = _apply_pattern(_EMAIL_PATTERN_CACHE[domain], first, last, domain)
        v = lm_validate(candidate)
        if v.get("email_status") == "valid":
            return (candidate, f"seed_pattern:{_EMAIL_PATTERN_CACHE[domain]}")
    # Priority 4: try common patterns with validation
    fl, ll = first.lower().strip(), last.lower().strip()
    fi = fl[0] if fl else ""
    for p in [f"{fl}.{ll}@{domain}", f"{fl}-{ll}@{domain}", f"{fl}{ll}@{domain}",
              f"{fi}{ll}@{domain}", f"{fl}@{domain}"]:
        v = lm_validate(p)
        if v.get("email_status") == "valid":
            # Cache discovered pattern
            pat = _extract_pattern(p, first, last)
            if pat: _EMAIL_PATTERN_CACHE[domain] = pat
            return (p, "pattern_validated")
    return (None, None)

def web_research_leaders(company):
    """When Apollo misses leadership, search web for founders. Handles multiple name formats."""
    cands = {}
    queries = [
        f'"{company}" founder president principal',
        f'"{company}" CEO COO "managing director"',
        f'"{company}" owner principal partner',
        f'"{company}" leadership team',
    ]
    role_re = r"(founder|co-founder|president|principal|managing\s+partner|managing\s+director|ceo|coo|owner|chief\s+executive|chief\s+operating)"
    for q in queries:
        for r in fc_search(q, 5):
            blob = f"{r.get('title','')} {r.get('description','') or ''}"
            # Pattern A: "First Last, Title" or "First Last is Title"
            for m in re.finditer(rf"([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+)\s*,?\s*(?:is\s+)?(?:the\s+)?{role_re}", blob, re.I):
                name, role = m.group(1).strip(), m.group(2).lower()
                if name not in cands: cands[name] = {"role": role}
            # Pattern B: "Title First Last" (e.g., "President John Smith")
            for m in re.finditer(rf"\b{role_re}\s+([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+)", blob, re.I):
                role, name = m.group(1).lower(), m.group(2).strip()
                if name not in cands: cands[name] = {"role": role}
            # Pattern C: "Lastname, Firstname, ... Title" (LA county records, PDF-style)
            for m in re.finditer(rf"([A-Z][a-z]+)\s*,\s*([A-Z][a-z]+)\s*,[^,]*,\s*{role_re}", blob, re.I):
                last, first, role = m.group(1), m.group(2), m.group(3).lower()
                name = f"{first} {last}"
                if name not in cands: cands[name] = {"role": role}
        time.sleep(0.15)
    return cands

def try_firm_namesake(company, domain):
    """Fix: For firms named after a person (e.g., 'Don Dennis Law', 'Gutman Law'),
    try enriching the namesake directly. Apollo often has them under a 'None' title.
    Only runs when company name strongly suggests "Person Lastname + firm type"."""
    # Require a law-firm-like suffix in the name — strongest signal of "named after partner"
    firm_suffix = re.search(r"\s+(law|pc|pllc|llp|attorneys?)\b", company, flags=re.I)
    if not firm_suffix:
        return None
    # Strip the suffix to isolate the person's name
    name_part = re.sub(r"\s+(law|pc|pllc|llp|llc|group|firm|associates|partners|attorneys?)\b.*", "", company, flags=re.I).strip()
    parts = name_part.split()
    if len(parts) < 2 or len(parts) > 3:
        return None
    # Skip corporate-sounding names
    common_words = {"hills","business","management","properties","capital","group","fertility","health","medical","institute","centre","center","mama","por","dios"}
    if any(p.lower() in common_words for p in parts):
        return None
    first, last = parts[0], parts[-1]
    enr = apollo_enrich(first=first, last=last, domain=domain)
    if not enr.get("first_name"):
        return None
    email, method = find_email(enr["first_name"], enr["last_name"], domain, enr.get("email"))
    return {
        "first": enr.get("first_name"), "last": enr.get("last_name"),
        "title": enr.get("title") or "Partner (firm's namesake)",
        "city": enr.get("city"), "linkedin": enr.get("linkedin_url"),
        "email": email, "method": method or "no_email",
        "source": "firm_namesake",
        "is_leadership": True,
    }

def find_candidates(company, domain):
    """Return list of up to 3 contacts, ranked by seniority + verification."""
    candidates = []

    # Path 1: Apollo people search with LA filter (leadership titles)
    apollo_leaders = apollo_search(domain, LEADERSHIP_TITLES, LA_FILTER, n=5)
    for p in apollo_leaders[:3]:
        enr = apollo_enrich(pid=p["id"])
        first, last = enr.get("first_name",""), enr.get("last_name","")
        if not first: continue
        email, method = find_email(first, last, domain, enr.get("email"))
        # Fix: surface even if no email — mark as "needs manual email lookup"
        candidates.append({
            "first": first, "last": last,
            "title": enr.get("title","") or p.get("title",""),
            "city": enr.get("city"), "linkedin": enr.get("linkedin_url"),
            "email": email, "method": method or "no_email_manual_lookup_needed",
            "source": "apollo_leaders",
            "is_leadership": is_leadership(enr.get("title") or p.get("title","")),
        })

    # Path 1b: Apollo search with LA filter, NO title restriction
    # CRITICAL: only accept people whose title is leadership/ops-level OR clearly senior (title=None often means unlisted owner/partner).
    # Non-leadership functional roles (compliance, insurance, paralegal, accountant, etc.) are NEVER the right stakeholder for lease decisions.
    NON_STAKEHOLDER_TITLES = [
        "intern","assistant","coordinator","accountant","analyst","associate attorney","paralegal",
        "compliance","insurance","legal counsel","bookkeeper","administrator","assistant manager",
        "receptionist","secretary","clerk","customer service","support","specialist","consultant",
        "marketing","engineer","developer","designer","editor","writer","researcher","technician",
    ]
    if not candidates:
        apollo_any = apollo_search(domain, [], LA_FILTER, n=5)
        for p in apollo_any[:3]:
            enr = apollo_enrich(pid=p["id"])
            first, last = enr.get("first_name",""), enr.get("last_name","")
            if not first: continue
            t = (enr.get("title","") or "").lower()
            # Reject clearly non-stakeholder roles
            if any(j in t for j in NON_STAKEHOLDER_TITLES):
                continue
            # Accept if leadership OR if title is blank (often signals senior unlisted owner at small firm)
            # Reject everything else — functional roles like "Asset Manager" aren't lease decision makers
            if t and not is_leadership(t):
                continue
            email, method = find_email(first, last, domain, enr.get("email"))
            if email:
                candidates.append({
                    "first": first, "last": last,
                    "title": enr.get("title","") or "(title unlisted, likely senior)",
                    "city": enr.get("city"), "linkedin": enr.get("linkedin_url"),
                    "email": email, "method": method,
                    "source": "apollo_la_any",
                    "is_leadership": is_leadership(enr.get("title","") or ""),
                })

    # Path 1c: Try firm-namesake for small firms (Don Dennis Law → Don Dennis)
    if not any(c.get("email") for c in candidates):
        namesake = try_firm_namesake(company, domain)
        if namesake:
            already = any(c["first"].lower() == namesake["first"].lower() and
                          c["last"].lower() == namesake["last"].lower() for c in candidates)
            if not already:
                candidates.append(namesake)

    # Path 2: Web research for founders (always run if <2 leadership candidates)
    leadership_count = sum(1 for c in candidates if c["is_leadership"])
    if leadership_count < 2:
        web = web_research_leaders(company)
        for name, info in list(web.items())[:5]:
            parts = name.split()
            if len(parts) < 2: continue
            first, last = parts[0], parts[-1]
            if any(c["first"].lower() == first.lower() and c["last"].lower() == last.lower() for c in candidates):
                continue
            enr = apollo_enrich(first=first, last=last, domain=domain)
            email, method = find_email(first, last, domain, enr.get("email"))
            if email:
                candidates.append({
                    "first": first, "last": last,
                    "title": enr.get("title") or info["role"].title(),
                    "city": enr.get("city"), "linkedin": enr.get("linkedin_url"),
                    "email": email, "method": method,
                    "source": "web_research",
                    "is_leadership": True,
                })

    # Path 3: LM employees as last resort
    if not candidates:
        for e in lm_employees(domain)[:3]:
            first = (e.get("first_name") or "").title()
            last = (e.get("last_name") or "").title()
            if not first: continue
            email, method = find_email(first, last, domain)
            if email:
                candidates.append({
                    "first": first, "last": last,
                    "title": e.get("title",""),
                    "city": None, "linkedin": None,
                    "email": email, "method": method,
                    "source": "lm_employees",
                    "is_leadership": is_leadership(e.get("title","")),
                })

    # Rank: leadership first, then by location match, then by method quality
    def score(c):
        s = 0
        if c["is_leadership"]: s += 10
        if c.get("city") and any(m in c["city"].lower() for m in ["los angeles","beverly hills","santa monica"]): s += 5
        if c["method"] == "apollo_verified": s += 3
        elif c["method"] == "lm_finder": s += 2
        elif c["method"] == "pattern_validated": s += 1
        return -s
    candidates.sort(key=score)
    return candidates[:3]

# ============ STEP 5: DRAFT EMAIL ============
def draft_body(contact, neighbor, vacancy, kurt):
    phrase = {
        "next door":"right next door to yours",
        "same floor":"on the same floor as yours",
        "floor above":"on the floor right above yours",
        "floor below":"on the floor right below yours",
    }.get(neighbor.get("relation","next door"), "right next door to yours")
    return f"""Hey {contact['first']},

Kurt Davis with {kurt['firm']}. I handle office tenant representation in {kurt['submarket']}, and while we have not had the chance to connect, I wanted to reach out with something timely.

The suite {phrase} at the {vacancy['building_name']} just hit the market, {vacancy['sqft']:,} RSF. My team has worked with a few other groups in and around your building, and figured this was worth passing along.

If you have any needs for expansion or restructuring your layout, this could be a unique opportunity to leverage.

If valuable to you, I would be happy to set up a quick 15 minute call or meeting, or send over additional info on where your building is currently executing lease deals.

Best,
Kurt Davis
{kurt['firm']}"""

# ============ STEP 6: RENDER HTML ============
def render_html(vacancy, results, kurt):
    css = """
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body { font-family: 'Inter', -apple-system, sans-serif; background: #FAFAF8; color: #1a1a1a; padding: 40px; max-width: 1100px; margin: 0 auto; }
    h1 { font-size: 28px; color: #0055FF; margin-bottom: 8px; }
    .meta { color: #555; font-size: 14px; margin-bottom: 32px; }
    .badge { display: inline-block; background: #0055FF; color: white; font-size: 11px; font-weight: 600; padding: 3px 10px; border-radius: 100px; margin-bottom: 12px; letter-spacing: 0.5px; text-transform: uppercase; }
    .vacancy-card { background: white; padding: 22px 28px; border-radius: 12px; border: 1px solid #e5e5e5; margin-bottom: 40px; }
    .vacancy-card h2 { font-size: 17px; margin-bottom: 6px; }
    .neighbor { background: white; padding: 28px 32px; border-radius: 12px; border: 1px solid #e5e5e5; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }
    .neighbor-header { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 16px; border-bottom: 1px solid #eee; padding-bottom: 16px; }
    .neighbor-header h3 { font-size: 18px; }
    .neighbor-header .meta-right { font-size: 13px; color: #888; }
    .status-ready { color: #065f46; background: #d1fae5; padding: 3px 10px; border-radius: 100px; font-size: 11px; font-weight: 600; }
    .status-review { color: #92400e; background: #fef3c7; padding: 3px 10px; border-radius: 100px; font-size: 11px; font-weight: 600; }
    .status-fail { color: #991b1b; background: #fee2e2; padding: 3px 10px; border-radius: 100px; font-size: 11px; font-weight: 600; }
    .contact { border-left: 3px solid #e5e5e5; padding: 14px 20px; margin: 12px 0; background: #fafafa; border-radius: 6px; }
    .contact.primary { border-left-color: #10b981; background: #f0fdf4; }
    .contact .name { font-weight: 600; font-size: 15px; }
    .contact .title { color: #555; font-size: 13px; margin-top: 2px; }
    .contact .email { font-family: ui-monospace, monospace; color: #0055FF; font-size: 13px; margin-top: 4px; }
    .contact .source { color: #888; font-size: 11px; margin-top: 6px; text-transform: uppercase; letter-spacing: 0.5px; }
    .draft { background: #f8fafc; border: 1px solid #e5e5e5; border-radius: 8px; padding: 16px 20px; margin-top: 12px; font-size: 13px; line-height: 1.6; white-space: pre-wrap; color: #333; }
    .notes { color: #888; font-size: 12px; margin-top: 8px; font-style: italic; }
    .footer { text-align: center; color: #aaa; font-size: 12px; margin-top: 40px; padding-top: 20px; border-top: 1px solid #eee; }
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    """
    html_parts = [f"""<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Kurt — {html.escape(vacancy['building_name'])}</title><style>{css}</style></head><body>
<span class="badge">Kurt × OpenLine</span>
<h1>Outreach Brief — {html.escape(vacancy['building_name'])}</h1>
<div class="meta">{html.escape(vacancy['address'])}</div>
<div class="vacancy-card">
  <h2>Vacancy</h2>
  <div>Floor {vacancy['floor']}, Suite {vacancy['suite']} · {vacancy['sqft']:,} SF · {html.escape(vacancy.get('use','Office'))} · {html.escape(vacancy.get('rent','Rent TBD'))}</div>
</div>
"""]

    for r in results:
        status_class = f"status-{r['status']}"
        status_label = {"ready":"READY","review":"REVIEW","fail":"NO CONTACT"}[r['status']]
        html_parts.append(f"""<div class="neighbor">
  <div class="neighbor-header">
    <div>
      <h3>{html.escape(r['neighbor']['company'])}</h3>
      <div class="meta-right" style="font-size:13px; color:#555; margin-top:4px;">Suite {r['neighbor']['suite']} · {r['neighbor']['relation']}</div>
    </div>
    <div>
      <span class="{status_class}">{status_label}</span>
      <div class="meta-right" style="margin-top:4px;">Adjacency: {html.escape(r['adjacency'])}</div>
    </div>
  </div>
""")

        if not r["candidates"]:
            html_parts.append(f'<div class="notes">No contacts found. Reasons: {html.escape(", ".join(r.get("notes",[])))}</div>')
        else:
            for i, c in enumerate(r["candidates"]):
                cls = "contact primary" if i == 0 else "contact"
                link = f' · <a href="{html.escape(c["linkedin"])}" target="_blank">LinkedIn</a>' if c.get("linkedin") else ""
                city = f' · {html.escape(c["city"])}' if c.get("city") else ""
                email_display = html.escape(c['email']) if c.get('email') else '<em style="color:#888">email needs manual lookup</em>'
                html_parts.append(f"""<div class="{cls}">
  <div class="name">{html.escape(c['first'])} {html.escape(c['last'])}</div>
  <div class="title">{html.escape(c.get('title','') or 'Title unknown')}{city}{link}</div>
  <div class="email">{email_display}</div>
  <div class="source">via {html.escape(c['source'])} · {html.escape(c.get('method','')or '')} {"· LEADERSHIP" if c.get("is_leadership") else ""}</div>
</div>""")
            # Draft for top candidate only
            draft = draft_body(r["candidates"][0], r["neighbor"], vacancy, kurt)
            html_parts.append(f'<div class="draft">{html.escape(draft)}</div>')

        html_parts.append("</div>")

    html_parts.append('<div class="footer">Generated by OpenLine</div></body></html>')
    return "".join(html_parts)

# ============ MAIN ============
def main():
    vacancy = json.loads((BASE / "vacancy.json").read_text())
    kurt = {"firm": "[Kurt's Firm]", "submarket": "Beverly Hills / West LA"}

    print(f"\n{'='*72}")
    print(f"Vacancy: {vacancy['address']}")
    print(f"Floor {vacancy['floor']}, Suite {vacancy['suite']} · {vacancy['sqft']} SF")
    print(f"{'='*72}\n")

    # Use provided neighbors if available, else run discovery
    if vacancy.get("neighbors"):
        print(f"Using {len(vacancy['neighbors'])} pre-discovered neighbors from vacancy.json")
        neighbors = vacancy["neighbors"]
    else:
        print("Running auto-discovery...")
        neighbors = discover_neighbors(vacancy)
    print()

    results = []
    for n in neighbors:
        print(f"━━━ {n['company']} (Suite {n['suite']}, {n['relation']}) ━━━")
        result = {"neighbor": n, "candidates": [], "notes": []}

        domain = n.get("domain") or resolve_domain(n["company"], n.get("url"))
        if not domain:
            print(f"  ✗ No domain (person brand or indie)")
            result["adjacency"] = "no_domain"
            result["status"] = "fail"
            result["notes"].append("no_domain_resolved")
            results.append(result)
            continue
        print(f"  Domain: {domain}")

        tier, ev = verify_adjacency(domain, vacancy["short_address"], n["suite"], vacancy["building_name"])
        result["adjacency"] = tier
        print(f"  Adjacency: {tier}")
        if tier == "no_match":
            result["status"] = "fail"
            result["notes"].append(f"not_at_building:{ev[:40]}")
            results.append(result); continue

        cands = find_candidates(n["company"], domain)
        result["candidates"] = cands
        if cands:
            best = cands[0]
            print(f"  ✓ Top: {best['first']} {best['last']} ({best.get('title','?')}) <{best['email']}>")
            if len(cands) > 1:
                print(f"    + {len(cands) - 1} alt(s)")
            result["status"] = "ready" if tier in ("lm_verified","site_verified") and best.get("is_leadership") else "review"
        else:
            result["status"] = "fail"
            result["notes"].append("no_candidates_found")
            print(f"  ✗ No contacts found")
        results.append(result)
        print()
        time.sleep(0.2)

    # Output
    (BASE / "output.json").write_text(json.dumps({"vacancy": vacancy, "results": results}, indent=2, default=str))
    (BASE / "output.html").write_text(render_html(vacancy, results, kurt))

    # Summary
    ready = [r for r in results if r["status"] == "ready"]
    review = [r for r in results if r["status"] == "review"]
    fail = [r for r in results if r["status"] == "fail"]
    print(f"\n{'='*72}\nSUMMARY\n{'='*72}")
    print(f"READY:  {len(ready)} (pass all gates, leadership contact found)")
    print(f"REVIEW: {len(review)} (contact found but something less than ideal)")
    print(f"FAIL:   {len(fail)} (no contact or not at building)")
    print(f"\nOutput: {BASE}/output.html")

if __name__ == "__main__":
    main()
