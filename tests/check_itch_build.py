"""The itch.io build (scripts/build_itch.py) must tag every moneyhunters.co.uk link
with utm_source=itch&utm_medium=game_page&utm_campaign=itch_page while keeping Umami,
the newsletter iframe and all site links intact (itch allows outbound links; nothing
is portal-stripped). Run: python3 tests/check_itch_build.py"""
import re, subprocess, pathlib, sys

root = pathlib.Path(__file__).resolve().parent.parent
build = subprocess.run([sys.executable, str(root / "scripts" / "build_itch.py")], capture_output=True, text=True)
print(build.stdout.strip())
if build.returncode != 0:
    print(build.stderr.strip()); print("FAIL: build_itch.py failed"); sys.exit(1)

html = (root / "itch" / "build" / "coinsworth-itch.html").read_text(encoding="utf-8")
UTM = "utm_source=itch&utm_medium=game_page&utm_campaign=itch_page"
fail = []
if UTM not in html: fail.append("utm triple missing entirely")
if html.count(UTM) < 5: fail.append(f"only {html.count(UTM)} tagged links, expected at least 5")
if "utm_source=share" in html: fail.append("old share tag survived")
if "utm_campaign=end_screen" in html: fail.append("old end-screen tag survived")
if 'cloud.umami.is/script.js' not in html: fail.append("Umami script missing (must be kept for itch)")
if "sibforms.com" not in html: fail.append("newsletter iframe missing (nothing should be stripped for itch)")
if "mhTrack" not in html: fail.append("mhTrack missing")
# guide links keep ?guide=..&src=coinsworth for site logic, with the utm appended
gl = re.search(r"guideURL=.*", html)
if not gl: fail.append("guideURL not found")
elif "src=coinsworth" not in gl.group(0) or UTM not in gl.group(0):
    fail.append("guideURL lost src=coinsworth or the utm append: " + gl.group(0)[:200])
if fail:
    print("FAIL"); print(*fail, sep="\n"); sys.exit(1)
print(f"itch build check passed: {html.count(UTM)} tagged links, Umami + newsletter + site links intact")
