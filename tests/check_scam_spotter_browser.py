"""Browser checks for /scam-spotter/ (PR: daily scam spotter).

Verifies with the real page JS in headless Chromium: deterministic daily
selection, exact share-text formatting, a full click-through playthrough with
localStorage persistence, graceful behaviour when localStorage is blocked,
and that only the three allowed events fire. Skips cleanly when Playwright or
its Chromium binary is unavailable, like check_offer_pages_browser.py.
"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("SKIP check_scam_spotter_browser: playwright not installed")
    sys.exit(0)

SHELL = sorted((ROOT.parent / ".cache" / "ms-playwright").glob("chromium_headless_shell-*")) \
    + sorted(Path(os.environ.get("HOME", "/root"), ".cache/ms-playwright").glob("chromium_headless_shell-*"))
if not SHELL:
    print("SKIP check_scam_spotter_browser: no chromium headless shell installed")
    sys.exit(0)

STUB_UMAMI = """
window.__events = [];
window.umami = { track: function(n, d) { window.__events.push([n, d === undefined ? null : d]); } };
window.__copied = null;
if (!('share' in navigator)) {}
Object.defineProperty(navigator, 'share', { value: undefined });
Object.defineProperty(navigator, 'clipboard', { value: { writeText: function(t) { window.__copied = t; return Promise.resolve(); } } });
"""

BLOCK_LS = "Object.defineProperty(window, 'localStorage', { get: function() { throw new Error('blocked'); } });"

def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port

def open_page(browser, port, init=""):
    ctx = browser.new_context()
    if init:
        ctx.add_init_script(init + "\n" + STUB_UMAMI)
    else:
        ctx.add_init_script(STUB_UMAMI)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}/scam-spotter/index.html")
    page.wait_for_timeout(300)
    return ctx, page, errs

def play_through(page):
    page.locator("#go").click()
    for _ in range(5):
        page.wait_for_selector("#app .opt")
        page.locator("#app .opt").nth(0).click()
        page.wait_for_selector("#nx")
        page.locator("#nx").click()
    page.wait_for_selector("#sh")

def main():
    port = free_port()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    bad = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--no-sandbox"])

            # 1) deterministic daily selection
            ctx, page, errs = open_page(browser, port)
            days = ["2026-11-29", "2026-11-28", "2026-11-27", "2026-12-14", "2027-01-01"]
            picks = {}
            for day in days:
                ids = page.evaluate(f"SS_PICK('{day}').map(q => q.id)")
                picks[day] = ids
                if len(ids) != 5:
                    bad.append(f"pick {day}: {len(ids)} questions, expected 5")
                if len(set(ids)) != 5:
                    bad.append(f"pick {day}: duplicate ids {ids}")
            if picks["2026-11-29"] != page.evaluate("SS_PICK('2026-11-29').map(q => q.id)"):
                bad.append("same day picked different questions on repeat call")
            all_ids = set(page.evaluate("SS_POOL.map(q => q.id)"))
            for day, ids in picks.items():
                for i in ids:
                    if i not in all_ids:
                        bad.append(f"pick {day}: unknown id {i}")
            diffs = sum(1 for a in range(len(days) - 1) for b in range(a + 1, len(days))
                        if picks[days[a]] != picks[days[b]])
            if diffs != (len(days) * (len(days) - 1)) // 2:
                bad.append("some different days picked identical sets")
            if errs:
                bad.append(f"page errors: {errs}")
            ctx.close()

            # 2) exact share-text formatting
            ctx, page, errs = open_page(browser, port)
            got = page.evaluate("SS_SHARE([true, false, true, true, false], '2026-11-29')")
            want = ("Scam Spotter 2026-11-29: 3/5 🟩🟥🟩🟩🟥\n"
                    "Can you spot a scam? https://moneyhunters.co.uk/scam-spotter/"
                    "?utm_source=share&utm_medium=scam-spotter")
            if got != want:
                bad.append(f"share text mismatch:\n got: {got!r}\nwant: {want!r}")
            got = page.evaluate("SS_SHARE([false, false, false, false, false], '2026-12-01')")
            if "0/5 🟥🟥🟥🟥🟥" not in got:
                bad.append(f"all-wrong share text wrong: {got!r}")
            ctx.close()

            # 3) full playthrough, persistence and events
            ctx, page, errs = open_page(browser, port)
            play_through(page)
            if "/5 today" not in page.locator("#app").inner_text():
                bad.append("result screen missing score")
            if page.locator("#app .grid").count() != 1:
                bad.append("result screen missing emoji grid")
            st = page.evaluate("JSON.parse(localStorage.getItem('scamSpotter'))")
            if not st.get("done") or len(st.get("answers", [])) != 5:
                bad.append(f"state not saved correctly: {st}")
            if st.get("streak") != 1:
                bad.append(f"first-day streak should be 1: {st.get('streak')}")
            if st.get("day") != page.evaluate("new Date().toISOString().slice(0,10)"):
                bad.append("state day is not today (UTC)")
            names = [e[0] for e in page.evaluate("window.__events")]
            if names != ["scam-spotter-start", "scam-spotter-complete"]:
                bad.append(f"unexpected event sequence before share: {names}")
            # share-click stub records the exact share text
            page.locator("#sh").click()
            page.wait_for_timeout(200)
            copied = page.evaluate("window.__copied")
            want2 = page.evaluate("SS_SHARE(JSON.parse(localStorage.getItem('scamSpotter')).answers, JSON.parse(localStorage.getItem('scamSpotter')).day)")
            if copied != want2:
                bad.append(f"copied share text != rendered share text:\n {copied!r}\n {want2!r}")
            if "Copied to clipboard." not in page.locator("#shnote").inner_text():
                bad.append("clipboard fallback note missing")
            names2 = [e[0] for e in page.evaluate("window.__events")]
            if names2 != ["scam-spotter-start", "scam-spotter-complete", "share-click"]:
                bad.append(f"event sequence after share: {names2}")
            if errs:
                bad.append(f"page errors: {errs}")
            ctx.close()

            # 4) localStorage blocked: page still works, no crash
            ctx, page, errs = open_page(browser, port, init=BLOCK_LS)
            play_through(page)
            if "/5 today" not in page.locator("#app").inner_text():
                bad.append("result screen missing with localStorage blocked")
            if errs:
                bad.append(f"page errors with localStorage blocked: {errs}")
            ctx.close()

            browser.close()
    finally:
        srv.terminate()
        srv.wait(timeout=5)

    if bad:
        print("FAIL", len(bad))
        for b in bad:
            print(" -", b)
        return 1
    print("OK scam spotter browser checks: determinism, share text, playthrough, events, localStorage-blocked")
    return 0

if __name__ == "__main__":
    sys.exit(main())
