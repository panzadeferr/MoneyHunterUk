#!/usr/bin/env python3
"""Every JSON-LD block on a public page must parse as JSON.
Added 2 Jan 2027 after Search Console reported 'Unparsable structured data'
on bank-switch.html (a trailing comma)."""
import glob, json, re, sys
files = glob.glob("*.html") + glob.glob("guides/**/*.html", recursive=True) + glob.glob("offers/**/*.html", recursive=True) + glob.glob("after-christmas/*.html") + glob.glob("play/*.html")
bad = []
n = 0
for f in sorted(files):
    s = open(f, encoding="utf-8", errors="ignore").read()
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', s, re.S):
        n += 1
        try:
            json.loads(m.group(1))
        except Exception as e:
            bad.append(f"{f}: {e}")
if bad:
    print("FAIL: unparsable JSON-LD"); print(*bad, sep="\n"); sys.exit(1)
print(f"OK JSON-LD: {n} blocks parse")
