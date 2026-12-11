"""Fail if a git conflict marker was committed in a site file."""
import pathlib, re, sys
bad = []
for p in pathlib.Path(".").rglob("*"):
    if not p.is_file() or ".git" in p.parts or "node_modules" in p.parts:
        continue
    if p.suffix not in {".html", ".json", ".py", ".js", ".mjs", ".xml", ".txt", ".md", ".yml", ".css"}:
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except Exception:
        continue
    if re.search(r"^(<<<<<<< |>>>>>>> )", text, re.M):
        bad.append(str(p))
if bad:
    print("Conflict markers found in:", *bad, sep="\n - ")
    sys.exit(1)
print("No conflict markers.")
