"""Shared mobile navigation for Money Hunters UK pages."""

JS_LINK = '<script src="/site-chrome.js" defer></script>'

TOGGLE = (
    '<button class="mh-nav-toggle" type="button" aria-expanded="false" '
    'aria-controls="mhNavDrawer" aria-label="Open menu"><span></span></button>'
)

DRAWER = """<div class="mh-nav-drawer" id="mhNavDrawer" hidden>
  <a href="/offers.html">Offers</a>
  <a href="/bank-switch.html">Bank switches</a>
  <a href="/guides/">Guides</a>
  <a href="/about.html">About</a>
  <a href="mailto:hello@moneyhunters.co.uk">Contact</a>
</div>"""

HEADER = f"""<header class="mh-site-header">
  <a class="mh-site-brand" href="/">Money<span>Hunters</span></a>
  <div class="mh-site-links">
    <a href="/offers.html">Offers</a>
    <a href="/bank-switch.html">Bank switches</a>
    <a href="/guides/">Guides</a>
    <a href="/about.html">About</a>
    <a href="mailto:hello@moneyhunters.co.uk">Contact</a>
  </div>
  {TOGGLE}
</header>
{DRAWER}"""


def with_toggle(bar_html):
    """Insert the menu button before the last closing tag of a header bar."""
    if "mh-nav-toggle" in bar_html:
        return bar_html
    if bar_html.endswith("</div>"):
        return bar_html[: -len("</div>")] + TOGGLE + "</div>"
    return bar_html + TOGGLE
