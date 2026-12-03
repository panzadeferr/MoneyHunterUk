#!/usr/bin/env python3
"""Trading.com wording lock. Wording was supplied by Trading.com Compliance on 27 Nov 2026 and approved to
publish in writing on 30 Nov 2026 (Invest account only, no CFD promotion). It must stay exactly as supplied.
Checks data/partner-slots.json (the card shown on the homepage and in the app) and the built guide page.
Fails if a required line changed, if there is no Ad label, or if a tracking link appears before Trading.com
send one. Run: python3 tests/check_trading.py"""
import json,re,sys,html
slot=json.load(open("data/partner-slots.json",encoding="utf-8"))["slots"]
pg=open("guides/trading-com-invest-account/index.html",encoding="utf-8").read()
P=" ".join(html.unescape(re.sub(r"<[^>]+>"," ",pg)).split())
fail=[]
RISK="Investing in shares involves risks. The value of your investments may increase and decrease and this may result in losing all your invested capital. Any references to past performance are no guarantee of future returns or future performance."
COMPANY="Trading.com Markets UK Limited operates under the trading name trading.com. Authorised and regulated by the Financial Conduct Authority (FRN 705428). Incorporated in England and Wales (no. 09436004), registered address: Coppergate House, 10 Whites Row, Spitalfields, London, E1 7NF."
COMM="Money Hunters is paid a commission by Trading.com if you open an account."
if len(slot)!=1:fail.append("expected one Trading.com slot in data/partner-slots.json, found %d"%len(slot))
else:
    s=slot[0]
    card=s["body"]+"\n"+s["risk"]+"\n"+s["company"]+"\n"+s["commission"]
    for r in ["£0 commission on shares and ETFs. *Other fees apply",
      "Customer offer: Investing credit of 5% on deposits (up to £5,000 in shares and ETFs). T&Cs apply.",
      "*0.25% currency conversion fee on trades in a currency different from your account currency. Taxes and levies such as UK Stamp Duty and PTM Levy may apply. Minimum deposit £50.",
      RISK,COMPANY,COMM,"Not financial advice."]:
        if r not in card:fail.append("card missing required wording: "+r[:70])
    if s["ad_label"]!="Ad":fail.append("card is not labelled Ad")
    if s["url"]:fail.append("card has a link; add one only when Trading.com send the tracking link")
for r in ["£0 commission on shares and ETFs. *Other fees apply.",
  "No custody fees, no withdrawal fees and no inactivity fees apply to the Trading.com Investment Account.",
  "A 0.25% currency conversion fee applies when trading securities in a currency different from your account currency.",
  "Government taxes and levies, including UK Stamp Duty and PTM Levy where applicable, may also apply.",
  "The minimum deposit for the Investment Account is £50.",
  "Eligible new Trading.com Investment Account clients may receive investment credit equal to 5% of qualifying deposits, up to a cumulative maximum credit value of £5,000. The investment credit can only be used for investment purposes and is subject to eligibility requirements and Terms & Conditions.",
  "Existing Trading.com clients may be eligible to receive a referral reward when an invited friend opens, verifies and funds a Trading.com Investment Account and invests at least once. Terms and eligibility requirements apply.",
  "This guide promotes the Investment Account only, not CFDs.",RISK,COMPANY,COMM,"Last checked date: 27/11/2026","Ad: this page contains an affiliate link."]:
    if r not in P:fail.append("page missing required wording: "+r[:70])
if "[Trading.com to" in P or "Placeholder" in P:fail.append("placeholder text left on page")
if re.search(r'href="https?://[^"]*trading\.com',pg,re.I):fail.append("page links out to Trading.com before a tracking link was supplied")
if re.search(r"(?i)free money|guaranteed|risk[- ]free|\bearn £",P):fail.append("banned claim wording on page")
if fail:
    print("Trading.com check FAILED:");print(*fail,sep="\n  - ");sys.exit(1)
print("Trading.com check passed: wording locked on card and page, Ad label, no tracking link yet")
