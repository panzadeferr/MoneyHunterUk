#!/usr/bin/env python3
"""Build the itch.io variant of Coinsworth from play/index.html.

itch allows outbound website links and we WANT them: the whole point of the
itch page is sending players to moneyhunters.co.uk. So unlike the portal build,
nothing is stripped (Umami analytics, newsletter iframe and all site links stay).

Every moneyhunters.co.uk link the game can emit is tagged
    utm_source=itch&utm_medium=game_page&utm_campaign=itch_page
so itch-page traffic is one measurable bucket in Umami. The site's own
?guide=...&src=coinsworth parameters are kept so site logic still recognises
the game as the source.

Usage: python3 scripts/build_itch.py   (writes itch/build/coinsworth-itch.html)
itch.io accepts a single self-contained HTML file as an HTML5 upload.
"""
import re, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "play" / "index.html"
OUT = ROOT / "itch" / "build" / "coinsworth-itch.html"
UTM = "utm_source=itch&utm_medium=game_page&utm_campaign=itch_page"

html = SRC.read_text(encoding="utf-8")

# 1) shareWin play link (was utm_source=share)
html, n1 = re.subn(
    r'"https://moneyhunters\.co\.uk/play/\?utm_source=share"',
    f'"https://moneyhunters.co.uk/play/?{UTM}"', html)

# 2) end-screen CTA (was coinsworth/game/end_screen)
html, n2 = re.subn(
    r'utm_source=coinsworth&utm_medium=game&utm_campaign=end_screen', UTM, html)

# 3) guide links from guideURL(): keep ?guide=..&src=coinsworth[&q=..], append the utm triple
html, n3 = re.subn(
    r'\$\{SITE\}/app\.html\?guide=\$\{id\}&src=coinsworth(\$\{qid\?`&q=\$\{encodeURIComponent\(qid\)\}`:""\})',
    rf'${{SITE}}/app.html?guide=${{id}}&src=coinsworth\1&{UTM}', html)

# 4) shareScore beat-my-score link (had no utm)
html, n4 = re.subn(
    r'"https://moneyhunters\.co\.uk/beat/\?c="\+S\.coins\+"&l="\+S\.lvl',
    f'"https://moneyhunters.co.uk/beat/?c="+S.coins+"&l="+S.lvl+"&{UTM}"', html)

# 5) privacy links (any occurrence, followed by a quote)
html, n5 = re.subn(
    r'(https://moneyhunters\.co\.uk/privacy\.html)(?=")',
    rf'\1?{UTM}', html)

for name, n in (("shareWin", n1), ("end screen", n2), ("guideURL", n3), ("shareScore", n4), ("privacy", n5)):
    if n == 0:
        print(f"FAIL: no match for {name}; play/index.html changed, update this script"); sys.exit(1)

# Robust check: old tags gone, new tag present at every known spot, assets kept.
assert "utm_source=share" not in html, "old share tag survived"
assert "utm_campaign=end_screen" not in html, "old end-screen tag survived"
spots = html.count(UTM)
if spots < 5:
    print(f"FAIL: expected at least 5 tagged links (shareWin, end screen, guideURL, shareScore, privacy), found {spots}"); sys.exit(1)

if 'cloud.umami.is/script.js' not in html:
    print("FAIL: Umami script missing"); sys.exit(1)
if 'sibforms.com' not in html:
    print("FAIL: newsletter iframe should stay (nothing is stripped for itch)"); sys.exit(1)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(html, encoding="utf-8")
print(f"OK: itch build {OUT.name} ({OUT.stat().st_size/1024/1024:.2f} MB), tagged spots: shareWin={n1} end={n2} guides={n3} beat={n4} privacy={n5}")
