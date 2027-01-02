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
sys.path.insert(0, str(ROOT / "scripts"))
from site_footer import CSS_LINK, FOOTER as SITE_FOOTER
from site_nav import HEADER, JS_LINK
DATA = ROOT / "all_deals.json"
OUT = ROOT / "offers.html"
SITEMAP = ROOT / "sitemap.xml"
SITE = "https://moneyhunters.co.uk"
APP = ROOT / "app.html"


def ref_markers():
    """Referral-link markers, read from app.html so both pages stay in sync."""
    m = re.search(r"const REF_MARKERS=\[(.*?)\];", APP.read_text(encoding="utf-8"), re.S)
    return re.findall(r"'([^']+)'", m.group(1)) if m else []


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", html.unescape(str(text)).lower()).strip("-")[:60] or "offer"


def _provider_sites():
    try:
        return json.loads((ROOT / "data" / "provider_sites.json").read_text(encoding="utf-8")).get("sites", {})
    except Exception:
        return {}


# Referral codes the owner approved for public pages (2 Dec 2026). Their links are the
# provider's plain homepage, so the code is what makes the referral. All other codes stay private.
PUBLIC_CODES = {"jamdoughnut": "8TGF"}



def public_code(deal):
    code = PUBLIC_CODES.get(re.sub(r"[^a-z0-9]", "", str(deal.get("store", "")).lower()))
    return code if code and deal.get("code") == code else ""


def _landing_pages():
    """(store key, type) -> slug, for indexable offer landing pages only."""
    try:
        reg = json.loads((ROOT / "offers" / "index.json").read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for slug in reg.get("pages", []):
        f = ROOT / "offers" / slug / "index.html"
        if not f.exists():
            continue
        m = re.search(r'data-key="([a-z0-9]+):([a-z_]+)"', f.read_text(encoding="utf-8"))
        if m:
            out[(m.group(1), m.group(2))] = slug
    return out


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


# Brokers whose main product is leveraged (CFD / spread betting). We do not promote these.
# Matched on a lower-cased store name with spaces and punctuation removed.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import offer_policy as pol  # noqa: E402

HIDDEN_STORES = {"etoro", "xtb", "trading212", "trading212cfd"}

RISK_WARNING = pol.RISK_WARNING
_OLD_RISK = (
    "Capital at risk. The value of investments can fall as well as rise and you may get back less "
    "than you put in. Nothing here is advice or a personal recommendation. Check that a firm is on "
    "the FCA register before you use it."
)

# Wording we do not use. "Free" implies no conditions, so scraped text is rewritten on display.
_WORDING = [
    (re.compile(r"\bfree\s+shares?\b", re.I), "share bonus"),
    (re.compile(r"\bfree\s+money\b", re.I), "bonus"),
    (re.compile(r"\bguaranteed\b", re.I), "possible"),
    (re.compile(r"\brisk[- ]free\b", re.I), "lower-risk"),
]


def plain(text):
    return pol.plain(text)


def store_key(deal):
    return re.sub(r"[^a-z0-9]", "", str(deal.get("store", "")).lower())


def is_hidden(deal):
    if store_key(deal) in HIDDEN_STORES or pol.is_hidden_provider(deal.get("store")):
        return True
    st = pol.state_for(STATE, deal.get("store"))
    return bool(st.get("hidden"))


def money_bits(deal):
    """Amount text. A 'was £X (-N%)' comparison is only valid for supermarket price rows;
    for referral, bank and investing rows 'original_price' is the scraper's entry cost, not a
    previous price, so it is never shown there."""
    out = []
    price = str(deal.get("deal_price") or "")
    was = str(deal.get("original_price") or "")
    saving = deal.get("saving_percent")
    if price:
        out.append(pol.display_amount({}, price, "")[0])
    if (deal.get("type") == "supermarket" and was
            and was not in ("£0", "£0.00", "0", "0.00") and saving and 0 < saving < 100):
        out.append("was {} (-{}%)".format(was, saving))
    return " ".join(out)


def verify_text(deal, checked):
    """Plain wording about how recently a human checked this amount."""
    lv = str(deal.get("last_verified") or "")[:10]
    try:
        vd = datetime.strptime(lv, "%Y-%m-%d")
        age = (datetime.strptime(checked[:10], "%Y-%m-%d") - vd).days
        label = vd.strftime("%-d %b %Y") if sys.platform != "win32" else lv
    except ValueError:
        return "from the daily scrape and not individually checked, so verify it on the provider's page"
    if age > 30:
        return "last checked {}, which is over 30 days ago, so verify it on the provider's page".format(label)
    return "last checked {}, verify it on the provider's page".format(label)


STATE = pol.load_state()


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
    seen_rows = set()
    for d in deals:
        if is_hidden(d):
            continue
        dk = (store_key(d), str(d.get("deal_price") or "").strip().lower(), d.get("type"))
        if dk in seen_rows:
            continue
        seen_rows.add(dk)
        t = d.get("type") or "megalist"
        if pol.state_for(STATE, d.get("store")).get("status") == "ended":
            t = "ended"
        if t in ("pension",):
            t = "invest"
        if t == "freebies":
            t = "earn"
        groups.setdefault(t, []).append(d)

    n_shown = sum(len(v) for v in groups.values())
    sections = []
    jsonld_items = []
    used_anchors = set()
    sites = _provider_sites()
    landing = _landing_pages()
    seen_types = set()
    for t, label in GROUP_ORDER + FALLBACK_GROUPS + [("ended", "Ended offers (kept so old links still work)")]:
        if t in seen_types or t not in groups:
            continue
        seen_types.add(t)
        rows = []
        for d in sorted(groups[t], key=lambda x: str(x.get("store", "")).lower()):
            store = html.escape(str(d.get("store", "")))
            st = pol.state_for(STATE, d.get("store"))
            item = html.escape(plain(str(d.get("item", ""))))
            amt = html.escape(money_bits(d))
            _ov = (st.get("amount_override") or {}).get("value")
            if _ov and not pol.is_investing(st) and t != "invest":
                amt = html.escape(str(_ov))
            investing = pol.is_investing(st) or t == "invest"
            risk_html = ""
            if investing:
                # investing: no £ figure unless the provider's own page states a maximum (max_claim), else type + "value varies"
                a_txt, _note = pol.display_amount(dict(st, investing="yes") if not pol.is_investing(st) else st, "", "")
                amt = html.escape(a_txt)
                item = "Sign-up offer. Conditions, such as a minimum deposit or time limit, are on the provider's page."
                risk_html = '<p class="risk"><strong>Risk warning:</strong> {}</p>'.format(html.escape(RISK_WARNING))
            elif pol.is_premier(str(d.get("store", "")) + " " + str(d.get("item", ""))):
                a_txt, _note = pol.display_amount(st, d.get("deal_price"), str(d.get("store", "")) + " " + str(d.get("item", "")))
                if a_txt != str(d.get("deal_price") or ""):
                    amt = html.escape(a_txt)
                    item = "Premier account switch. The provider's eligibility conditions are on its own page."
            link = html.escape(str(d.get("link", "")), quote=True)
            if not store or not item:
                continue
            if t == "ended":
                amt = ""
                item = "This offer has ended."
            amt_html = '<span class="amt">{}</span>'.format(amt) if amt else ""
            anchor = _slug(store)
            if anchor in used_anchors:
                anchor = _slug("{} {}".format(store, item))
            n_try = 2
            base_anchor = anchor
            while anchor in used_anchors:
                anchor = "{}-{}".format(base_anchor, n_try)
                n_try += 1
            used_anchors.add(anchor)
            jsonld_items.append({
                "@type": "ListItem",
                "position": len(jsonld_items) + 1,
                "name": html.unescape("{} {}".format(store, amt)).strip(),
                "url": "{}/offers.html#{}".format(SITE, anchor),
            })
            if t == "ended":
                link_html = "Ended, no link."
            elif public_code(d):
                link_html = (
                    '<span class="ad">Ad</span> referral code <strong>{}</strong>, enter it at sign-up'
                    " · we may earn a commission · "
                    '<a href="{}" data-ref="1" rel="sponsored nofollow noopener" target="_blank">{}\'s site</a>'.format(
                        public_code(d), link, store)
                )
            elif is_referral(d, markers):
                link_html = (
                    '<span class="ad">Ad</span> '
                    '<a href="{}" rel="sponsored nofollow noopener" target="_blank">referral link</a>'
                    " · we may earn a commission".format(link)
                )
                plain_url = sites.get(pol.key(html.unescape(store)))
                if plain_url:
                    link_html += ' · <a href="{}" rel="nofollow noopener" target="_blank">{}\'s own site (no referral)</a>'.format(
                        html.escape(plain_url, quote=True), html.escape(html.unescape(store)))
            else:
                link_html = '<a href="{}" rel="nofollow noopener" target="_blank">provider\'s own page</a>'.format(link)
            ver = "ended" if t == "ended" else html.escape(pol.verification_label(st))
            if t != "ended" and st.get("source_url") and pol.verified_by_fetch(st):
                ver = '<a href="{}" rel="nofollow noopener" target="_blank">{}</a>'.format(html.escape(st["source_url"], quote=True), ver)
            page = landing.get((store_key(d), "invest" if t == "pension" else t))
            if page and t != "ended":
                link_html += ' · <a href="/offers/{}/">More about this offer</a>'.format(page)
            rows.append(
                '<div class="offer" id="{}">'
                "<h3>{} {}</h3>"
                "<p>{} · {}</p>{}"
                "<p>{}</p></div>".format(anchor, store, amt_html, item, ver, risk_html, link_html)
            )
        if rows:
            warn = '<p class="risk"><strong>Risk warning:</strong> {}</p>\n'.format(html.escape(RISK_WARNING)) if t == "invest" else ""
            sections.append("<h2>{} ({})</h2>\n{}{}".format(html.escape(label), len(rows), warn, "\n".join(rows)))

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
        n=len(jsonld_items),
        sections="\n".join(sections),
        jsonld=jsonld,
        css=CSS_LINK,
        site_header=HEADER,
        js=JS_LINK,
        site_footer=SITE_FOOTER,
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
{css}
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

.risk {{ border: 1px solid var(--tm); border-radius: 8px; padding: 8px 10px; font-size: 13px; }}
.ad {{ display: inline-block; font-size: 11px; font-weight: 800; color: var(--bg); background: var(--tm); border-radius: 4px; padding: 0 6px; }}
.cta {{ margin-top: 32px; padding: 16px 20px; background: var(--bg2); border: 1px solid var(--line); border-radius: 12px; }}
</style>
<script>try{{var q=new URLSearchParams(location.search).get('mh_me');if(q==='1')localStorage.setItem('umami.disabled','1');else if(q==='0')localStorage.removeItem('umami.disabled')}}catch(e){{}}</script><script defer src="https://cloud.umami.is/script.js" data-website-id="f9d2c068-643f-4cfc-847e-c22fec24bafe"></script>
<script>window.mhTrack=function(n,d){{try{{if(window.umami&&umami.track)umami.track(n,d)}}catch(e){{}}}};</script>
<script>
document.addEventListener('click', function(e) {{
  var a = e.target && e.target.closest ? e.target.closest('a[href^="http"]') : null;
  if (!a) return;
  var href = a.getAttribute('href') || '';
  if (href.indexOf('moneyhunters.co.uk') !== -1) return;
  mhTrack('outbound_click', {{ url: href.slice(0, 200), page: location.pathname }});
  var card = a.closest('li,article,tr,.offer,.card'); var h = card && card.querySelector('h3,h2,strong'); mhTrack('offer-click', {{ offer: (h ? h.textContent : href).trim().slice(0, 60), page: location.pathname, referral: /sponsored/.test(a.rel || '') }});
}});
</script>
</head>
<body>
{site_header}
<div class="wrap">
<h1>UK money offers ({month})</h1>
<p class="updated">{n} tracked offers · last checked {checked} · moneyhunters.co.uk · independent, not financial advice</p>
<p class="risk"><strong>Investing:</strong> capital at risk. Offers are not advice or a personal recommendation, and amounts are not promised. Check a firm is on the FCA register before you use it.</p>
<p>Amounts are as shown on each retailer's own page when last scraped. Conditions apply and each retailer's page is the source of truth. Links marked <span class="ad">Ad</span> are our referral links: if you sign up through one, we may earn a commission. It never changes what we list or the order. Other links go to the provider's own page.</p>
{sections}
{jsonld}
<div class="cta"><p><a href="/app.html">Open the full interactive board →</a> · <a href="/guides/">Read the guides →</a> · <a href="/play/">Play Coinsworth →</a> · <a href="/newsletter.html">Newsletter →</a> · <a href="/privacy.html">Privacy</a></p></div>
</div>
{site_footer}
{js}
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
