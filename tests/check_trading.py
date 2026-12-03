#!/usr/bin/env python3
"""Trading.com placement check. The wording was supplied by Trading.com Compliance on 27 Nov 2026 and
approved to publish in writing on 30 Nov 2026 (Invest account only, no CFD promotion). It must stay exactly
as supplied. Fails if a required line is missing from the guide page or the app card, if the card is not
labelled Ad, or if a tracking link appears before Trading.com has supplied one.
Run: python3 tests/check_trading.py"""
import re,sys,html
page=open("invest/trading-com/index.html",encoding="utf-8").read()
app=open("app.html",encoding="utf-8").read()
def text(t):return " ".join(html.unescape(re.sub(r"<[^>]+>"," ",t)).split())
P=text(page)
m=re.search(r"function tradingComCard\(tag\) \{(.*?)\n    \}\n",app,re.S)
fail=[]
if not m:fail.append("app.html: tradingComCard() not found")
C=text(" ".join(re.findall(r"'([^']*)'",m.group(1)))) if m else ""
RISK="Investing in shares involves risks. The value of your investments may increase and decrease and this may result in losing all your invested capital. Any references to past performance are no guarantee of future returns or future performance."
COMPANY="Trading.com Markets UK Limited operates under the trading name trading.com. Authorised and regulated by the Financial Conduct Authority (FRN 705428). Incorporated in England and Wales (no. 09436004), registered address: Coppergate House, 10 Whites Row, Spitalfields, London, E1 7NF."
COMM="Money Hunters is paid a commission by Trading.com if you open an account."
for name,T,req in (("card",C,[ "£0 commission on shares and ETFs. *Other fees apply",
  "Customer offer: Investing credit of 5% on deposits (up to £5,000 in shares and ETFs). T&Cs apply.",
  "*0.25% currency conversion fee on trades in a currency different from your account currency. Taxes and levies such as UK Stamp Duty and PTM Levy may apply. Minimum deposit £50.",
  RISK,COMPANY,COMM,"Not financial advice.","Ad"]),
 ("page",P,["£0 commission on shares and ETFs. *Other fees apply.",
  "No custody fees, no withdrawal fees and no inactivity fees apply to the Trading.com Investment Account.",
  "A 0.25% currency conversion fee applies when trading securities in a currency different from your account currency.",
  "Government taxes and levies, including UK Stamp Duty and PTM Levy where applicable, may also apply.",
  "The minimum deposit for the Investment Account is £50.",
  "Eligible new Trading.com Investment Account clients may receive investment credit equal to 5% of qualifying deposits, up to a cumulative maximum credit value of £5,000. The investment credit can only be used for investment purposes and is subject to eligibility requirements and Terms & Conditions.",
  "Existing Trading.com clients may be eligible to receive a referral reward when an invited friend opens, verifies and funds a Trading.com Investment Account and invests at least once. Terms and eligibility requirements apply.",
  "This guide promotes the Investment Account only, not CFDs.",RISK,COMPANY,COMM,"Last checked date: 27/11/2026","Not financial advice"])):
    for r in req:
        if r not in T:fail.append(f"{name}: missing required wording: {r[:70]}")
if not re.search(r'class="tc-ad">Ad<',app):fail.append("card: Ad label missing")
if "[Trading.com to" in page or "[Trading.com to" in app:fail.append("placeholder text left in")
for t,n in ((page,"page"),(app,"app.html")):
    seg=t if n=="page" else (m.group(1) if m else "")
    if re.search(r"(?i)\bCFD",seg.replace("not CFDs","").replace("no CFD","")):fail.append(f"{n}: CFD mentioned beyond 'not CFDs'")
    if re.search(r"(?i)trading\.com/[a-z/]*\?|tracking|click\.trading|href=\"https?://[^\"]*trading\.com",seg):fail.append(f"{n}: Trading.com external/tracking link present before Trading.com supplied one")
    if re.search(r"(?i)free money|guaranteed|risk[- ]free|\bearn £",seg):fail.append(f"{n}: banned claim wording")
if fail:
    print("Trading.com check FAILED:");print(*fail,sep="\n  - ");sys.exit(1)
print("Trading.com check passed: required wording present on card and page, Ad label, no CFD promotion, no tracking link")
