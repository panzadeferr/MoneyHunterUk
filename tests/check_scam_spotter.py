"""Static checks for /scam-spotter/ (PR: daily scam spotter)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "scam-spotter/index.html"
TITLE = "Scam Spotter: daily scam-or-not quiz | Money Hunters UK"
DESC = "A daily scam-or-not quiz: five questions from the Coinsworth bank on real UK scam patterns. The same five for everyone each day. Not financial advice."
DISCLAIMER = "General information, not financial advice. For adults."
EVENTS = {"scam-spotter-start", "scam-spotter-complete", "share-click"}

def main():
    s = PAGE.read_text()
    fails = []
    def check(name, ok, detail=""):
        if not ok:
            fails.append(f"{name}: {detail}")

    title = re.search(r"<title>(.*?)</title>", s).group(1)
    check("title", title == TITLE, f"got {title!r}")
    check("title length", 50 <= len(title) <= 60, f"{len(title)}")
    desc = re.search(r'<meta name="description" content="([^"]*)"', s).group(1)
    check("description", desc == DESC and 150 <= len(desc) <= 160, f"{len(desc)}")
    check("canonical", '<link rel="canonical" href="https://moneyhunters.co.uk/scam-spotter/">' in s)
    check("og:image", '<meta property="og:image" content="https://moneyhunters.co.uk/scam-spotter/og.png">' in s)
    check("og:title", '<meta property="og:title" content="Scam Spotter: daily scam-or-not quiz">' in s)
    check("one H1", s.count("<h1>") == 1)
    check("disclaimer", s.count(DISCLAIMER) >= 2, f"{s.count(DISCLAIMER)} occurrences, need top + footer")
    check("og.png exists", (ROOT / "scam-spotter/og.png").exists())

    check("mh_me opt-out", "mh_me" in s)
    check("umami script", "cloud.umami.is/script.js" in s)

    # embedded question pool
    m = re.search(r"var POOL=(\[.*?\]);\n", s, re.S)
    check("pool embedded", m is not None)
    if m:
        pool = json.loads(m.group(1))
        check("pool size >= 30", len(pool) >= 30, str(len(pool)))
        slugs = set()
        for q in pool:
            check(f"{q.get('id')} fields", all(k in q for k in ("id", "q", "o", "a", "e", "g")), str(q)[:80])
            check(f"{q.get('id')} options", len(q.get("o", [])) == 3, str(len(q.get("o", []))))
            check(f"{q.get('id')} answer index", isinstance(q.get("a"), int) and 0 <= q["a"] < len(q.get("o", [])))
            check(f"{q.get('id')} explanation", bool((q.get("e") or "").strip()))
            g = q.get("g", "")
            slugs.add(g)
            check(f"{q.get('id')} guide exists", (ROOT / "guides" / g / "index.html").exists(), g)
        check("scam-only guides", slugs <= {
            "investment-and-crypto-scams", "phishing-texts-and-emails", "bank-impersonation-and-app-fraud",
            "reporting-scams-and-staying-secure", "job-scams-and-money-mules", "shopping-and-marketplace-scams",
            "subscription-clear-out"}, str(slugs))

    # events: only the three allowed, no per-answer tracking
    fired = set(re.findall(r'mhTrack\("([^"]+)"', s))
    check("events subset", fired <= EVENTS, str(fired - EVENTS) + " not allowed")
    check("all three events used", fired == EVENTS, str(fired))

    # share link carries the house share UTM
    check("share UTM", "utm_source=share&utm_medium=scam-spotter" in s)

    # no data leaves the page beyond the three events: no fetch/XHR in our JS
    js = s.split("<script>\n(function()", 1)[-1]
    check("no fetch", "fetch(" not in js and "XMLHttpRequest" not in js)
    check("localStorage wrapped", "lsGet" in js and "lsSet" in js and "catch(e)" in js)

    # house rules: banned phrases in OUR copy, not in the embedded question bank
    # (question inv-017 quotes "guaranteed 20% a month" to teach that it is a scam signal)
    copy_outside_pool = re.sub(r"var POOL=\[.*?\];\n", "", s, flags=re.S).lower()
    for banned in ["free money", "guaranteed", "risk-free", "trading.com"]:
        check(f"banned absent: {banned}", banned not in copy_outside_pool)

    # entry points
    hp = (ROOT / "index.html").read_text()
    check("homepage link", 'href="/scam-spotter/"' in hp)
    play = (ROOT / "play/index.html").read_text()
    check("end-screen link", "scam-spotter/?utm_source=coinsworth&utm_medium=game&utm_campaign=end_screen" in play)

    # sitemap
    sm = (ROOT / "sitemap.xml").read_text()
    check("sitemap entry", re.search(r"scam-spotter/</loc>\s*<lastmod>2026-11-29</lastmod>", sm) is not None)

    if fails:
        print("FAIL", len(fails))
        for f in fails:
            print(" -", f)
        return 1
    print(f"OK scam spotter static checks: {len(pool)} questions, events, share UTM, sitemap, entry points")
    return 0

if __name__ == "__main__":
    sys.exit(main())
