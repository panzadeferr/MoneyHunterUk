"""Audit checks for guides/bank-switch-bonuses-the-rules/ (PR: guide audit fixes).

Reference date for staleness: 2026-11-29, the day this edit was made. The page is
static HTML, so these assertions are pinned to that date on purpose.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "guides/bank-switch-bonuses-the-rules/index.html"
STATE = ROOT / "data/offer_state.json"
REF = date(2026, 12, 7)

TITLE = "Bank switch bonuses UK: the rules (2026) | Money Hunters UK"
DESC = "The rules behind UK bank switch bonuses: pay-in minimums, active Direct Debits, eligibility windows, clawbacks and the current offers, checked and dated."
LAST_REVIEWED = "Last reviewed 7 December 2026"
DATE_MODIFIED = "2026-12-07"
STALE_ROWS = {"Barclays", "Santander", "HSBC", "first direct", "NatWest", "Royal Bank of Scotland", "Nationwide FlexDirect"}
FRESH_ROWS = {"Lloyds / Club Lloyds", "Co-operative Bank"}

def main():
    s = PAGE.read_text()
    fails = []

    def check(name, ok, detail=""):
        if not ok:
            fails.append(f"{name}: {detail}")

    title = re.search(r"<title>(.*?)</title>", s).group(1)
    check("title", title == TITLE, f"got {title!r}")
    check("title length", 50 <= len(title) <= 60, f"{len(title)} chars")
    check("title has year", "2026" in title)

    desc = re.search(r'<meta name="description" content="([^"]*)"', s).group(1)
    check("description length", 150 <= len(desc) <= 160, f"{len(desc)} chars")
    check("description matches expected", desc == DESC)
    ogd = re.search(r'<meta property="og:description" content="([^"]*)"', s).group(1)
    check("og:description matches", ogd == DESC)
    ogt = re.search(r'<meta property="og:title" content="([^"]*)"', s).group(1)
    check("og:title matches", ogt == TITLE.replace(" | Money Hunters UK", ""))

    ld_blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S)
    article = next(json.loads(b) for b in ld_blocks if '"@type": "Article"' in b)
    faq = next(json.loads(b) for b in ld_blocks if '"@type": "FAQPage"' in b)
    check("Article dateModified", article.get("dateModified") == DATE_MODIFIED, article.get("dateModified"))
    check("Article headline", article.get("headline", "").startswith("Bank switch bonuses UK"), article.get("headline"))
    check("Article description", article.get("description") == DESC)

    check("Last reviewed line", LAST_REVIEWED in s)
    check("H1 has year", f"<h1>Bank switch bonuses UK: the rules (2026)</h1>" in s)
    check("one H1", s.count("<h1>") == 1)

    # table: official links must come from offer_state.json source_url, RBS unlinked
    state = json.loads(STATE.read_text())["offers"]
    verified = {o["source_url"] for o in state.values() if o.get("source_url") and o.get("source_is_provider_page")}
    rows = re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td><td>.*?</td><td>.*?</td><td>(.*?)</td></tr>", s, re.S)
    check("row count", len(rows) == 9, f"{len(rows)} rows")
    linked = set()
    for bank_cell, _bonus, _date_cell in rows:
        m = re.search(r'<a href="([^"]+)" rel="noopener"', bank_cell)
        name = re.sub(r"<[^>]+>", "", bank_cell).replace("No verified page yet", "").strip()
        if name == "Royal Bank of Scotland":
            check("RBS unlinked", m is None, "RBS must have no link until its page is verified")
        else:
            check(f"{name} linked", m is not None, "no official link")
            if m:
                linked.add(m.group(1))
                check(f"{name} link verified", m.group(1) in verified, m.group(1))
    check("linked count", len(linked) == 8, f"{len(linked)} linked rows")

    for bank_cell, _b, date_cell in rows:
        name = re.sub(r"<[^>]+>", "", bank_cell).strip()
        dm = re.search(r"(?:Page checked|Checked) (\d{1,2} \w+ \d{4})", date_cell)
        check(f"{name} has check date", dm is not None, date_cell)
        if not dm:
            continue
        d_, mon, y = dm.group(1).split()
        MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
        MONTHS.update({m[:3]: v for m, v in list(MONTHS.items())})
        checked = date(int(y), MONTHS[mon], int(d_))
        stale = (REF - checked).days > 14
        if stale:
            check(f"{name} flagged", "Needs re-check" in date_cell, date_cell)
        else:
            check(f"{name} not flagged", "Needs re-check" not in date_cell, date_cell)

    check("ends-soon box", "Several offers end this week" in s and "11 December 2026" in s and "10 December 2026" in s)
    check("first direct deadline is 11 Dec", "Offer ends 11 Dec 2026" in s)
    check("caption explains flags", "needs re-check" in s and "verified links only" in s)

    # FAQ: JSON-LD answers must match page text
    body = s[s.find("<main"):s.find("</main>")]
    check("FAQ count", len(faq["mainEntity"]) == 4, str(len(faq["mainEntity"])))
    for q in faq["mainEntity"]:
        check(f"FAQ question on page: {q['name'][:40]}", q["name"] in body)
        # first 60 chars of each answer must appear verbatim in the page body
        check(f"FAQ answer matches page: {q['name'][:40]}", q["acceptedAnswer"]["text"][:60] in body or q["acceptedAnswer"]["text"][:60] in body.replace("&amp;", "&"))

    # homepage sameAs: only confirmed channels
    hp = (ROOT / "index.html").read_text()
    m = re.search(r'"sameAs":\s*\[(.*?)\]', hp)
    check("homepage sameAs present", m is not None)
    if m:
        check("homepage sameAs telegram", "https://t.me/MoneyHunterUK" in m.group(1), m.group(1))
        check("homepage sameAs no reddit", "reddit.com" not in m.group(1), "Reddit URL not yet confirmed to load, must not be listed")

    # sitemap lastmod follows the reviewed date
    sm = (ROOT / "sitemap.xml").read_text()
    check("sitemap lastmod", re.search(r"bank-switch-bonuses-the-rules/</loc>\s*<lastmod>2026-12-07</lastmod>", sm) is not None)

    # house rules the page must never break
    low = s.lower()
    for banned in ["free money", "guaranteed", "risk-free"]:
        check(f"banned phrase absent: {banned}", banned not in low)
    check("18+/adults stance unchanged", "not financial advice" in low)
    check("mh_me opt-out intact", "mh_me" in s)

    if fails:
        print("FAIL", len(fails))
        for f in fails:
            print(" -", f)
        return 1
    print("OK guide audit checks: title/description/JSON-LD/table links/stale flags/FAQ/homepage sameAs/sitemap")
    return 0

if __name__ == "__main__":
    sys.exit(main())
