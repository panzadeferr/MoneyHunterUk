#!/usr/bin/env python3
"""Insert the shared stylesheet and footer into public HTML pages."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from site_footer import CSS_LINK, FOOTER

FOOTER_RE = re.compile(r"<footer\b[^>]*>.*?</footer>", re.S | re.I)

SKIP = {
    ROOT / "googlecc13ef69c2d4cb3d.html",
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


def stamp(text):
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
