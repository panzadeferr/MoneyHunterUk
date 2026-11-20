"""Static offers page generator for Money Hunters UK.

Reads the deal payload the scraper builds (all_deals.json) and writes
offers.html: a plain, crawlable snapshot of today's tracked offers.
Facts only - store, item, amounts and dates come straight from the
scraper; no finance copy is authored here. Referral links are detected
with the same REF_MARKERS list app.html uses, and every one is labelled
"Ad" with a commission disclosure (CAP Code / ASA).

Usable standalone:  python3 scripts/make_offers_page.py
"""
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "all_deals.json"
OUT = ROOT / "offers.html"
SITEMAP = ROOT / "sitemap.xml"
SITE = "https://moneyhunters.co.uk"
APP = ROOT / "app.html"


def ref_markers():
    """Referral-link markers, read from app.html so both pages stay in sync."""
    m = re.search(r"const REF_MARKERS=\[(.*?)\];", APP.read_text(encoding="utf-8"), re.S)
    return re.findall(r"'([^']+)'", m.group(1)) if m else []


def slugify(text):
    """Lowercase ascii slug, e.g. "Barclays Premier" -> "barclays-premier"."""
    t = html.unescape(str(text)).lower().replace("&", " and ")
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t or "offer"


def assign_slugs(deals):
    """Stable anchors from the store name, not list position.

    Same store twice gets -2, -3 ... in a fixed order (type, then item), so an
    offer keeps its URL when other offers are added or removed.
    """
    counts = {}
    out = {}
    for d in sorted(deals, key=lambda x: (slugify(x.get("store", "")), str(x.get("type", "")), str(x.get("item", "")))):
        base = slugify(d.get("store", ""))
        counts[base] = counts.get(base, 0) + 1
        out[id(d)] = base if counts[base] == 1 else "{}-{}".format(base, counts[base])
    return out


def plain_wording(text):
    """No "free" share claims: a deposit is needed, so call it a share reward."""
    text = re.sub(r"\bFree Shares\b", "share rewards", text)
    text = re.sub(r"\bFree Share\b", "share reward", text)
    text = re.sub(r"\bfree shares\b", "share rewards", text)
    text = re.sub(r"\bfree share\b", "share reward", text)
    return text


def is_referral(deal, markers):
    blob = "{} {}".format(deal.get("link", ""), deal.get("code", ""))
    return any(mk in blob for mk in markers)

GROUP_ORDER = [
    ("bank_switch", "Bank switch bonuses"),
    ("invest", "Invest & pension bonuses"),
    ("cashback", "Cashback & deals"),
    ("utilities", "Utilities & broadband"),
    ("supermarket", "Supermarket prices"),
    ("referral", "Referral offers"),
    ("earn", "Earn & freebies"),
    ("megalist", "More offers"),
]
FALLBACK_GROUPS = [
    ("travel", "Travel"),
    ("business", "Business"),
    ("credit", "Credit"),
    ("transfer", "Transfers"),
    ("freebies", "Freebies"),
    ("pension", "Invest & pension bonuses"),
]


def money_bits(deal):
    out = []
    # "was" only for real shelf prices (supermarket). For bonuses, original_price
    # is the qualifying deposit, so "was £5000 (-2%)" would be wrong.
    real_price = deal.get("type") == "supermarket"
    price = str(deal.get("deal_price") or "")
    was = str(deal.get("original_price") or "")
    saving = deal.get("saving_percent")
    if price:
        out.append(price)
    # only show a "was" line when it is a real previous price, not a zero placeholder
    if real_price and was and was not in ("£0", "£0.00", "0", "0.00") and saving and 0 < saving < 100:
        out.append("was {} (-{}%)".format(was, saving))
    return " ".join(out)


def build_html():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    deals = data.get("deals") or []
    checked = data.get("last_updated") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    month = datetime.strptime(checked[:10], "%Y-%m-%d").strftime("%B %Y")
    checked_long = datetime.strptime(checked[:10], "%Y-%m-%d").strftime("%-d %B %Y") if sys.platform != "win32" else checked[:10]

    markers = ref_markers()
    if not markers:
        raise SystemExit("REF_MARKERS not found in app.html: refusing to build an unlabelled offers page")
    groups = {}
    for d in deals:
        t = d.get("type") or "megalist"
        if t in ("pension",):
            t = "invest"
        if t == "freebies":
            t = "earn"
        groups.setdefault(t, []).append(d)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ended = [dict(e, type=e.get("type") or "megalist") for e in (data.get("ended_deals") or [])]
    slugs = assign_slugs(list(deals) + ended)
    sections = []
    jsonld_items = []
    seen_types = set()

    def row_html(d, group):
        store = html.escape(plain_wording(str(d.get("store", ""))))
        item = html.escape(plain_wording(str(d.get("item", ""))))
        if not store or not item:
            return None
        anchor = slugs[id(d)]
        link = html.escape(str(d.get("link", "")), quote=True)
        scraped = html.escape(str(d.get("last_scraped") or d.get("last_updated") or checked)[:10])
        if group == "ended":
            return (
                '<div class="offer ended" id="{}"><h3>{}</h3>'
                "<p>{} · <strong>Ended {}</strong>. Kept here for reference; check the provider for any new offer.</p></div>"
            ).format(anchor, store, item, html.escape(str(d.get("expires") or "")[:10]))
        amt = html.escape(money_bits(d))
        amt_html = '<span class="amt">{}</span>'.format(amt) if amt else ""
        referral = is_referral(d, markers)
        # A person-verified date is only shown with a source link (the provider's own page).
        verified = str(d.get("last_verified") or "")[:10]
        source = str(d.get("source") or ("" if referral else d.get("link", "")))
        if verified and source:
            stale = ""
            try:
                if (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(verified, "%Y-%m-%d")).days > 30:
                    stale = " (may be out of date)"
            except ValueError:
                pass
            when = 'last verified {}{} · <a href="{}" rel="nofollow noopener" target="_blank">source</a>'.format(
                html.escape(verified), stale, html.escape(source, quote=True))
        else:
            when = "updated automatically {} · not verified by a person".format(scraped)
        jsonld_items.append({
            "@type": "ListItem",
            "position": len(jsonld_items) + 1,
            "name": html.unescape("{} {}".format(store, amt)).strip(),
            "url": "{}/offers.html#{}".format(SITE, anchor),
        })
        if referral:
            link_html = (
                '<span class="ad">Ad</span> Referral link: Money Hunters may be paid if you sign up. '
                '<a href="{}" rel="sponsored nofollow noopener" target="_blank">open offer</a>'.format(link)
            )
        elif verified and source:
            link_html = ""  # the "source" link above is already the provider's own page
        else:
            link_html = '<a href="{}" rel="nofollow noopener" target="_blank">provider\'s own page</a>'.format(link)
        return (
            '<div class="offer" id="{}">'
            "<h3>{} {}</h3>"
            "<p>{}</p></div>".format(anchor, store, amt_html, " · ".join(x for x in (item, when, link_html) if x))
        )

    for t, label in GROUP_ORDER + FALLBACK_GROUPS:
        if t in seen_types or t not in groups:
            continue
        seen_types.add(t)
        rows = []
        for d in sorted(groups[t], key=lambda x: str(x.get("store", "")).lower()):
            r = row_html(d, t)
            if r:
                rows.append(r)
        if rows:
            sections.append("<h2>{} ({})</h2>\n{}".format(html.escape(label), len(rows), "\n".join(rows)))
    ended_rows = [r for r in (row_html(d, "ended") for d in sorted(ended, key=lambda x: str(x.get("store", "")).lower())) if r]
    if ended_rows:
        sections.append("<h2>Ended offers ({})</h2>\n{}".format(len(ended_rows), "\n".join(ended_rows)))
    verified_n = sum(1 for d in deals if d.get("last_verified"))

    jsonld = ""
    if jsonld_items:
        doc = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": "UK money offers ({}), Money Hunters UK".format(month),
            "url": "{}/offers.html".format(SITE),
            "numberOfItems": len(jsonld_items),
            "itemListElement": jsonld_items,
        }
        jsonld = '<script type="application/ld+json">{}</script>'.format(
            json.dumps(doc, ensure_ascii=False)
        )
    page = PAGE.format(
        site=SITE,
        month=html.escape(month),
        checked=html.escape(checked_long),
        verified_n=verified_n,
        n=len(deals),
        sections="\n".join(sections),
        jsonld=jsonld,
    )
    OUT.write_text(page, encoding="utf-8")
    return len(deals)


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>UK money offers, updated daily ({month}) — Money Hunters UK</title>
<link rel="canonical" href="{site}/offers.html">
<meta name="description" content="Every offer in the Money Hunters UK tracker, rendered fresh from the daily scraper: bank switches, invest bonuses, cashback, utilities and supermarket prices. Conditions apply; each retailer's own page is the source of truth.">
<meta name="theme-color" content="#080b10">
<link rel="icon" type="image/png" href="/icon-192.png">
<style>
:root {{
  --bg: #080b10; --bg2: #0d1219; --g: #1fe887; --t: #f0f4f8; --tm: #8a9bb0; --tl: #4a5d72; --line: rgba(255,255,255,.06);
  --fh: 'Inter', sans-serif; --fb: 'DM Sans', sans-serif;
}}
*, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ background: var(--bg); font-family: var(--fb); color: var(--t); line-height: 1.7; }}
.wrap {{ max-width: 760px; margin: 0 auto; padding: 48px 24px 64px; }}
h1 {{ font-family: var(--fh); font-size: 30px; font-weight: 800; margin-bottom: 6px; }}
.updated {{ font-size: 13px; color: var(--tl); margin-bottom: 24px; }}
h2 {{ font-family: var(--fh); font-size: 19px; font-weight: 600; color: var(--g); margin: 32px 0 10px; }}
p, li {{ font-size: 15px; color: var(--tm); margin-bottom: 10px; }}
a {{ color: var(--g); }}
.offer {{ background: var(--bg2); border: 1px solid var(--line); border-radius: 12px; padding: 16px 20px; margin-bottom: 14px; }}
.offer h3 {{ font-family: var(--fh); font-size: 16px; font-weight: 600; color: var(--t); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px; }}
.offer h3 .amt {{ color: var(--g); font-weight: 800; }}
.offer p {{ margin: 6px 0 0; font-size: 14px; }}

.ad {{ display: inline-block; font-size: 11px; font-weight: 800; color: var(--bg); background: var(--tm); border-radius: 4px; padding: 0 6px; }}
.offer.ended {{ opacity: .6; }}
.cta {{ margin-top: 32px; padding: 16px 20px; background: var(--bg2); border: 1px solid var(--line); border-radius: 12px; }}
</style>
<script defer src="https://cloud.umami.is/script.js" data-website-id="f9d2c068-643f-4cfc-847e-c22fec24bafe"></script>
<script>window.mhTrack=function(n,d){{try{{if(window.umami&&umami.track)umami.track(n,d)}}catch(e){{}}}};</script>
<script>
document.addEventListener('click', function(e) {{
  var a = e.target && e.target.closest ? e.target.closest('a[href^="http"]') : null;
  if (!a) return;
  var href = a.getAttribute('href') || '';
  if (href.indexOf('moneyhunters.co.uk') !== -1) return;
  mhTrack('outbound_click', {{ url: href.slice(0, 200), page: location.pathname }});
}});
</script>
</head>
<body>
<div class="wrap">
<h1>UK money offers ({month})</h1>
<p class="updated">{n} tracked offers · amounts updated automatically {checked} · only offers marked "last verified" have been checked by a person ({verified_n} of {n}) · not financial advice</p>
<p>Amounts are collected automatically and may be out of date. Always read the provider's own terms before you act. An offer marked "last verified" was checked by a person against the provider's page on that date; every other amount has not been verified. Links marked <span class="ad">Ad</span> are our referral links: Money Hunters may be paid if you sign up through one, at no cost to you.</p>
{sections}
{jsonld}
<div class="cta"><p><a href="/app.html">Open the full interactive board →</a> · <a href="/guides/">Read the guides →</a> · <a href="/privacy.html">Privacy</a></p></div>
</div>
</body>
</html>
"""


def upsert_sitemap():
    if not SITEMAP.exists():
        return
    text = SITEMAP.read_text(encoding="utf-8")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entry = (
        "  <url>\n    <loc>{}/offers.html</loc>\n"
        "    <lastmod>{}</lastmod>\n"
        "    <changefreq>daily</changefreq>\n"
        "    <priority>0.9</priority>\n  </url>\n".format(SITE, today)
    )
    if "offers.html" in text:
        text = re.sub(
            r"(<loc>{}/offers\.html</loc>\s*<lastmod>)[^<]*(</lastmod>)".format(re.escape(SITE)),
            r"\g<1>{}\g<2>".format(today),
            text,
        )
    else:
        text = text.replace("</urlset>", entry + "</urlset>")
    SITEMAP.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    n = build_html()
    upsert_sitemap()
    print("offers.html written with {} deals; sitemap updated".format(n))
