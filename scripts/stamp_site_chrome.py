#!/usr/bin/env python3
"""Insert shared stylesheet, footer and mobile navigation into public HTML pages."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from site_footer import CSS_LINK, FOOTER
from site_nav import DRAWER, HEADER, JS_LINK, TOGGLE

FOOTER_RE = re.compile(r"<footer\b[^>]*>.*?</footer>", re.S | re.I)
TOP_RE = re.compile(r'<div class="top">.*?</div>', re.S)
OFFER_HEADER_RE = re.compile(r"<header><div class=\"wrap\">.*?</nav></div></header>", re.S)

SKIP = {
    ROOT / "googlecc13ef69c2d4cb3d.html",
    ROOT / "app.html",
    ROOT / "index.html",
    ROOT / "play" / "index.html",
    ROOT / "beat" / "index.html",
    ROOT / "game" / "index.html",
    ROOT / "guides" / "free-share-offers" / "index.html",
}


def html_files():
    files = []
    for p in ROOT.rglob("*.html"):
        if any(part in {".git", "scripts", "tests", "docs"} for part in p.parts):
            continue
        if p in SKIP:
            continue
        files.append(p)
    return sorted(files)


def stamp_footer(text):
    if "mh-site-footer" not in text:
        if FOOTER_RE.search(text):
            text = FOOTER_RE.sub(FOOTER.strip(), text, count=1)
        elif "</body>" in text:
            text = text.replace("</body>", FOOTER + "\n</body>", 1)
        elif "</html>" in text:
            text = text.replace("</html>", FOOTER + "\n</html>", 1)
        else:
            text = text.rstrip() + "\n" + FOOTER + "\n"
    if "site-chrome.css" not in text:
        if "</head>" in text:
            text = text.replace("</head>", CSS_LINK + "\n</head>", 1)
        else:
            text = CSS_LINK + "\n" + text
    return text


def stamp_nav(text):
    if "mh-nav-toggle" not in text:
        if TOP_RE.search(text):
            def add_top(match):
                bar = match.group(0)
                return bar[: -len("</div>")] + TOGGLE + "</div>\n" + DRAWER
            text = TOP_RE.sub(add_top, text, count=1)
        elif OFFER_HEADER_RE.search(text):
            def add_offer(match):
                block = match.group(0)
                block = block.replace("</nav></div></header>", "</nav>" + TOGGLE + "</div></header>", 1)
                return block + "\n" + DRAWER
            text = OFFER_HEADER_RE.sub(add_offer, text, count=1)
        elif "<body" in text:
            text = re.sub(r"(<body\b[^>]*>)", r"\1\n" + HEADER, text, count=1)
    if "site-chrome.js" not in text:
        if "</body>" in text:
            text = text.replace("</body>", JS_LINK + "\n</body>", 1)
        else:
            text = text.rstrip() + "\n" + JS_LINK + "\n"
    return text


def stamp(text):
    return stamp_nav(stamp_footer(text))


def main():
    changed = 0
    for path in html_files():
        original = path.read_text(encoding="utf-8")
        updated = stamp(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            changed += 1
    print(f"stamped {changed} html files")


if __name__ == "__main__":
    main()
