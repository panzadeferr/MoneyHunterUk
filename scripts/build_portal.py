#!/usr/bin/env python3
"""Build the self-contained CrazyGames portal variant of Coinsworth from play/index.html.

Portal rules (CrazyGames Basic Launch, docs.crazygames.com, read 28 Nov 2026):
initial download <= 50MB, SDK optional for Basic Launch, no external ads/links.
The generated build therefore strips everything that phones home or points off-platform:
the Umami analytics script, the Money Drop newsletter iframe, and the end-screen
anchors that link to moneyhunters.co.uk. Player-generated share text (shareWin /
shareScore) keeps its URLs: that is the player sharing, not an in-game ad.

Usage: python3 scripts/build_portal.py   (writes portals/build/crazygames/)
"""
import re, zipfile, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "play" / "index.html"
OUT_DIR = ROOT / "portals" / "build" / "crazygames"

html = SRC.read_text(encoding="utf-8")

# 1) Umami opt-out snippet + analytics script (external network call)
n1 = len(re.findall(r"<script>try\{var q=new URLSearchParams\(location\.search\)\.get\('mh_me'\).*?</script>\s*", html, flags=re.S))
html = re.sub(r"<script>try\{var q=new URLSearchParams\(location\.search\)\.get\('mh_me'\).*?</script>\s*", "", html, flags=re.S)
n2 = len(re.findall(r'<script defer src="https://cloud\.umami\.is/script\.js"[^>]*></script>\s*', html))
html = re.sub(r'<script defer src="https://cloud\.umami\.is/script\.js"[^>]*></script>\s*', "", html)

# 2) Money Drop newsletter iframe (external embed)
html, n3 = re.subn(r'<iframe loading="lazy" title="Subscribe to the Money Drop".*?</iframe>', "", html, flags=re.S)

# 3) All remaining off-platform anchors: replace the anchor with its inner text,
#    so no visible link leaves the platform (CrazyGames rejects games pushing other sites).
html, n4 = re.subn(r'<a class="learn" href="https://moneyhunters\.co\.uk/[^"]*"[^>]*>[^<]*</a>', "", html)
html, n5 = re.subn(r'<a class="learn" href="mailto:[^"]*"[^>]*>[^<]*</a>', "", html)
html, n6 = re.subn(r'<a\b[^>]*href="https?://[^"]*"[^>]*>(.*?)</a>', r"\1", html, flags=re.S)

# 4) Portal builds need no canonical, og: or twitter: meta pointing at our site.
html, n7 = re.subn(r'<link rel="canonical"[^>]*>\s*', "", html)
html, n8 = re.subn(r'<meta (?:property|name)="(?:og|twitter):[^>]*>\s*', "", html)

# 3b) Share buttons: player-generated share text points to moneyhunters.co.uk, which portals
#     may treat as pushing players off-platform. Remove the buttons and their handlers.
html, n9 = re.subn(r'\$\{B\.kind==="boss"\?`<button class="ghost wide" id="bshare">SHARE THIS WIN</button>`:""\}', "", html)
html, _n = re.subn(r"function (shareWin|shareScore)\([^)]*\)\{.*?\n\}\n", lambda m: "function "+m.group(1)+"(){}\n", html, flags=re.S)
html, n10 = re.subn(r'<button class="ghost wide" id="cshare">CHALLENGE A FRIEND</button>\s*', "", html)

# No other visible link may leave the platform: any remaining href= to an external host fails the build.
leftover = re.findall(r'href="(https?://[^"]*)"', html)
if leftover:
    print("FAIL: remaining external hrefs:", *leftover, sep="\n  "); sys.exit(1)

OUT_DIR.mkdir(parents=True, exist_ok=True)
out = OUT_DIR / "index.html"
out.write_text(html, encoding="utf-8")
zip_path = OUT_DIR / "coinsworth-crazygames.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(out, "index.html")
print(f"share buttons removed x{n9}+x{n10}")
print(f"OK: stripped umami x{n2} (opt-out x{n1}), newsletter iframe x{n3}, learn CTAs x{n4}+x{n5}, external anchors x{n6}, canonical x{n7}, og/twitter meta x{n8}")
print(f"build: {out} ({out.stat().st_size/1024/1024:.2f} MB) + {zip_path.name} ({zip_path.stat().st_size/1024/1024:.2f} MB zip)")

# Runtime off-platform references (not literal hrefs): the Playbook computer and "Read the guide"
# links are built in JS from SITE/guideURL and open moneyhunters.co.uk guides. This build does NOT
# remove them, so it is NOT yet portal-compliant. Print them so nobody assumes otherwise.
runtime = sorted(set(re.findall(r"https://moneyhunters\.co\.uk[^\"'`\s)]*", html)))
if runtime:
    print("WARNING: runtime off-platform references remain (guide links open the website):")
    for r in runtime: print("  ", r)
