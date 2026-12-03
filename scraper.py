"""
Complete Money Hunters Scraper
- 30+ manual offers (bank switches, referrals, cashback)
- Supermarket deals with stacked prices
- Telegram notifications
"""

import json
import os
import re
import sys
import time
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import List, Dict

# ============================================
# TELEGRAM SETUP (Optional)
def send_to_telegram(deal: Dict) -> bool:
    """Send a deal to Telegram channel"""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    try:
        import requests
        message = f"""
🛒 *{deal['store']}* - {deal['item']}
💰 Deal Price: {deal['deal_price']}
📊 Stacked Price: *£{deal['stacked_price']:.2f}*
💡 Save with {deal['best_payment_method']}
🔗 {deal['link']}
        """.strip()
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
        response = requests.post(url, json=payload, timeout=10)
        return response.status_code == 200
    except Exception:
        return False


# ============================================
# STACKING RATES (Per Store)
# ============================================

STACKING_RATES = {
    "Tesco": 5.3,
    "Sainsbury's": 4.4,
    "Asda": 4.5,
    "Iceland": 5.0,
    "Morrisons": 4.0,
    "Waitrose": 3.5,
    "Aldi": 2.0,
    "Lidl": 2.0
}

BEST_PAYMENT = {
    "Tesco": "EverUp (4.9%) + Clubcard",
    "Sainsbury's": "JamDoughnut (4.1%) + Nectar",
    "Asda": "Airtime Rewards (4%) + Asda Rewards",
    "Iceland": "TopCashback (3.5%) + Bonus Card",
    "Morrisons": "Cheddar (3%) + More Card",
    "Waitrose": "JamDoughnut (3.5%) + MyWaitrose",
    "Aldi": "No gift cards, but use cashback credit card",
    "Lidl": "No gift cards, but use cashback credit card"
}


# ============================================
# PROTECTED STORES (Alberto's referral links)
# ============================================

PROTECTED_STORES = {
    'lloyds','chase','natwest','first direct',
    'firstdirect','halifax','santander','barclays',
    'monzo','revolut','starling','hsbc','barclaycard',
    'nationwide','metro bank','co-op','cooperative',
    'tsb','virgin money','virgin','zopa','freetrade',
    'robinhood','webull','wealthify','wealthyhood',
    'plum','moneybox','pensionbee','pension bee',
    'ig group','ifast','charles stanley','aj bell',
    'ajbell','fidelity','vanguard','nutmeg','moneyfarm',
    'trading 212','trading212','j.p. morgan',
    'jp morgan','quilter','beanstalk','topcashback',
    'top cashback','quidco','rakuten','airtime',
    'cheddar','jam doughnut','jamdoughnut','everup',
    'ever up','slide','tide','worldfirst','world first',
    'amex','american express','wise','octopus',
    'trainpal','lebara','avios','curve','zilch',
    'glint','freecash','swagbucks','gemsloot',
    'cash in style','complete savings','snoop','chip',
    'currensea','ribbon','gousto','hellofresh',
    'hello fresh','moneysupermarket','vitality',
    'currensea','airwallex','prosper','chipapp',
}

def is_protected(store_name):
    name = store_name.lower().strip()
    for p in PROTECTED_STORES:
        if p in name or name in p:
            return True
    return False


def is_real_offer(deal):
    """
    Returns True only if this looks like a real 
    actionable offer, not a news article or guide.
    """
    store = deal.get('store','').strip()
    item = deal.get('item','').strip()
    price = deal.get('deal_price','').strip()
    link = deal.get('link','')
    
    # Must have a real reward amount
    if not price or price in ['Bonus','Deal','Free','0']:
        return False
    
    # Must have £ with actual number >= £5
    import re
    amounts = re.findall(r'£(\d+(?:\.\d{2})?)', price)
    if not amounts:
        return False
    if float(amounts[0]) < 5:
        return False
    
    # Store name must be reasonable length
    if len(store) < 2 or len(store) > 50:
        return False
    
    # Store name must not look like a sentence
    if len(store.split()) > 6:
        return False
        
    # Must not be a guide or article
    junk_words = [
        'how to','guide','tips','advice','explained',
        'what is','why you','should you','best way',
        'weekly','monthly','roundup','update','news',
        'warning','alert','scam','fraud','deals of',
        'top 10','top 5','everything you','megalist',
        'introduction','overview','summary','review of',
        'comparison','versus','vs ','opinion','thoughts',
    ]
    combined = (store + ' ' + item).lower()
    if any(w in combined for w in junk_words):
        return False
    
    # Must have a real URL (not just reddit homepage)
    junk_urls = [
        'reddit.com/r/beermoneyuk\n',
        'reddit.com/r/beermoneyuk/',
        'reddit.com/r/beermoneyuk"',
    ]
    if any(link == j or link.endswith(j) 
           for j in junk_urls):
        return False
    
    return True


# ============================================
# 30+ MANUAL OFFERS (Bank Switches, Referrals, Cashback)
# ============================================

def load_verified() -> Dict:
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "verified.json"), encoding="utf-8") as f:
            return {k.lower(): v for k, v in json.load(f).items() if not k.startswith("_")}
    except Exception as e:
        print(f"verified.json not loaded: {e}")
        return {}


VERIFIED = load_verified()


def _ref_markers():
    """Referral-link markers, read from app.html so scraper and pages stay in sync."""
    import re
    try:
        m = re.search(r"const REF_MARKERS=\[(.*?)\];", open("app.html", encoding="utf-8").read(), re.S)
        return re.findall(r"'([^']+)'", m.group(1)) if m else []
    except Exception:
        return []


# Providers whose referral terms ban public posting (Alberto decided 21 Nov 2026 to keep the
# existing curated links, but the scraper must never add more of them automatically).
REFLINK_SWAP_BLOCKED = {"freetrade", "chase", "chaseuk", "ig", "igsharedealingaccount", "igtrading",
                        "lightyear", "robinhood", "robinhooduk", "webull", "plum", "moneybox",
                        "trading212", "etoro", "xtb"}


def _offer_state_records():
    try:
        with open("data/offer_state.json", encoding="utf-8") as f:
            return json.load(f).get("offers", {})
    except Exception:
        return {}


def _swap_blocked(offer, state):
    """True when a manual offer's referral link must not be copied onto scraped deals."""
    name = offer.get("store") or offer.get("name") or ""
    k = re.sub(r"[^a-z0-9]", "", str(name).lower())
    if k in REFLINK_SWAP_BLOCKED or k.startswith(("freetrade", "chase", "ig", "lightyear", "robinhood", "webull")):
        return True
    st = state.get(k) or next((v for sk, v in state.items() if len(k) >= 4 and (k.startswith(sk) or sk.startswith(k))), None)
    text = " ".join(str(offer.get(x, "")) for x in ("badge", "category", "type")).lower()
    if any(w in text for w in ("invest", "pension", "crypto", "broker", "trading")):
        return True
    if st and (st.get("investing") in ("yes", "borderline") or st.get("crypto") or st.get("hidden")
               or st.get("fca_priority") == 1):
        return True
    return False


def apply_referral_links(deals, manual_offers):
    """Route scraped deals through the owned referral links in the manual offers
    list when the merchant already has one, so the feed earns like the curated
    list does. The app and offers.html auto-label these "Ad" via REF_MARKERS."""
    from urllib.parse import urlparse

    def host_of(url):
        try:
            host = urlparse(url).netloc.lower()
        except Exception:
            return ""
        return host[4:] if host.startswith("www.") else host

    markers = _ref_markers()
    state = _offer_state_records()
    ref_by_domain = {}
    for o in manual_offers:
        # Never route through a referral link for investing/crypto/broker offers,
        # hidden providers, or providers whose terms ban public referral links.
        if _swap_blocked(o, state):
            continue
        link = (o.get("link") or "").strip()
        host = host_of(link)
        if host and link and any(mk in link for mk in markers):
            ref_by_domain.setdefault(host, o)

    swapped = 0
    for d in deals:
        host = host_of(d.get("link", ""))
        ref = ref_by_domain.get(host)
        if ref and d.get("link") != ref["link"]:
            d["link"] = ref["link"]
            if not d.get("code") and ref.get("code"):
                d["code"] = ref["code"]
            swapped += 1
    print(f"   Referral link swap: {swapped} scraped deals now use owned referral links")
    return deals


def get_manual_offers() -> List[Dict]:
    """All your original BeermoneyUK offers"""
    return [
        # BANK SWITCH OFFERS
        {"store": "Lloyds Bank", "item": "Club Lloyds switch — £200", "deal_price": "£200", "link": "https://www.lloydsbank.com/current-accounts/switch.html", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "code": "", "steps": ["Open a Club Lloyds account and start the switch by 8 Jan 2027", "Switch using CASS with 3 active Direct Debits", "Get £200"], "timeFrame": "Start by 8 Jan 2027", "expires": "2027-01-08"},
        {"store": "Chase UK", "item": "Deposit £1,000 → £50", "deal_price": "£50", "link": "https://chase.co.uk/raf", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "code": "", "steps": ["Open account with the referral link", "If asked for a code, email hello@moneyhunters.co.uk to check one still works", "Deposit £1,000 in 30 days"], "timeFrame": "30 days"},
        {"store": "Monzo", "item": "Open via referral — random reward", "deal_price": "Varies", "link": "https://monzo.com/refer-a-friend", "original_price": "£0", "saving_percent": 0, "type": "referral", "code": "", "steps": ["Sign up via a friend's referral link", "Meet the conditions in Monzo's referral terms", "Get a random reward (value varies)"], "timeFrame": "Immediate"},
        {"store": "Revolut", "item": "Sign up via referral — reward shown in app (referrer gets £10-£200)", "deal_price": "Varies", "link": "https://revolut.com/referral/?referral-code=ludoviv2sq!NOV2-26-VR-GB-SAV-CTRL&geo-redirect", "original_price": "£0", "saving_percent": 0, "type": "referral", "code": "", "steps": ["Sign up with the link before 8 Dec 2026 and verify identity", "Add money, make 3 purchases of £5+", "Order a physical card", "Your own reward is shown in Revolut's app; the £10-£200 random reward is the referrer's"], "timeFrame": "Ends 8 Dec 2026", "expires": "2026-12-08"},
        {"store": "First Direct", "item": "Switch Account → £175 + £35", "deal_price": "£210", "link": "https://www.firstdirect.com/banking/switching-bank-accounts/", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "code": "", "steps": ["Switch using CASS with 2 Direct Debits or standing orders", "Within 45 days: pay in £1,000, make 5 card payments and log on", "Get £175 plus the £35 boost (accounts opened by 2 Dec 2026)"], "timeFrame": "45 days", "expires": "2026-12-02"},
        {"store": "Santander", "item": "Switch Account → £240 (+ £200 Regular Saver)", "deal_price": "£240", "link": "https://www.santander.co.uk/personal/support/current-accounts/switching", "original_price": "£1,500", "saving_percent": 0, "type": "bank_switch", "category": "bank", "code": "", "steps": ["Switch on or after 27 Oct 2026: full CASS switch to an Everyday Current Account", "Pay in £1,500 and keep 2 household Direct Debits within 60 days", "Pay £200 into a Santander Regular Saver", "Paid about 90 days after the switch request"], "timeFrame": "~90 days", "expires": "2026-12-09"},
        {"store": "NatWest", "item": "Switch Account → £200", "deal_price": "£200", "link": "https://www.natwest.com/current-accounts.html", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "code": "", "steps": ["Switch using CASS to a Select or Reward account", "Pay in £1,250 and log in to the NatWest app within 60 days", "Get £200"], "timeFrame": "30 days"},
        {"store": "HSBC", "item": "Full switch → £220", "deal_price": "£220", "link": "https://www.hsbc.co.uk/current-accounts/", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "category": "bank", "code": "", "steps": ["Open an HSBC Bank Account in the HSBC app (new HSBC and first direct customers only; check the exclusions on HSBC's page)", "Within 60 days complete a full CASS switch including 2 Direct Debits", "Pay in £2,000 and spend £500 on the debit card", "Wait for payment after HSBC checks the conditions"], "timeFrame": "~30 days", "expires": "2026-12-10"},
        {"store": "Nationwide", "item": "FlexDirect switch → £175", "deal_price": "£175", "link": "https://www.nationwide.co.uk/current-accounts/flexdirect", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "category": "bank", "code": "", "steps": ["Check you are switching from a non-Nationwide, non-Virgin Money account", "Have 2 Direct Debits active on the account you switch from", "Within 31 days: pay in £1,000 and make 1 debit card payment", "First Nationwide switch offer only"], "timeFrame": "~30 days"},
        
        # INVESTMENT OFFERS
        {"store": "Freetrade", "item": "Deposit £50 — Share bonus (£10-£100)", "deal_price": "£10-£100", "link": "https://magic.freetrade.io/join/alberto/6f308795", "original_price": "£50", "saving_percent": 80, "type": "invest", "code": "", "steps": ["Deposit £50 (net)", "Complete W-8BEN", "Get share bonus"], "timeFrame": "Few days"},
        {"store": "Robinhood", "item": "Deposit £1 → Share reward (value varies)", "deal_price": "Varies", "link": "https://join.robinhood.com/albertb-d5dfe0", "original_price": "£1", "saving_percent": 0, "type": "invest", "code": "", "steps": ["Deposit £1", "Get a share reward (value varies, usually small)"], "timeFrame": "Few days"},
        {"store": "Plum", "item": "Savings app (no fixed referral amount)", "deal_price": "Savings app", "link": "https://friends.withplum.com/r/RxK7c2fUNa", "original_price": "£0", "saving_percent": 100, "type": "invest", "code": "", "steps": ["Join Plum", "Referral rewards vary by campaign and some have none", "Check the current terms in the Plum app"], "timeFrame": ""},
        {"store": "Webull", "item": "Deposit £500, hold 60 days → share bonus", "deal_price": "Share bonus", "link": "https://www.webull-uk.com/s/zEUukbJam8GjmUxYhX", "original_price": "£500", "saving_percent": 0, "type": "invest", "code": "", "steps": ["Deposit £500", "Keep 60 days", "Receive fractional shares (random value). Capital at risk"], "timeFrame": "60 days"},
        {"store": "Wealthify", "item": "Invest £1,000 → £50 Bonus", "deal_price": "£50", "link": "https://invest.wealthify.com/refer/81122944", "original_price": "£1,000", "saving_percent": 5, "type": "invest", "code": "", "steps": ["Invest £1,000", "Hold 6 months", "Get £50"], "timeFrame": "6 months"},
        {"store": "Moneybox", "item": "Save & Invest - Great for DDs", "deal_price": "Bonus", "link": "https://www.moneyboxapp.com/refer-a-friend", "original_price": "£0", "saving_percent": 0, "type": "invest", "code": "", "steps": ["Download Moneybox", "Perfect for direct debits"], "timeFrame": "Ongoing"},
        
        # CASHBACK SITES
        {"store": "TopCashback", "item": "Cashback Site - £10 Bonus", "deal_price": "£10", "link": "https://www.topcashback.co.uk/ref/Panzadeferr/?source_id=4", "original_price": "£0", "saving_percent": 100, "type": "cashback", "code": "", "steps": ["Join TopCashback", "Shop through site"], "timeFrame": "Lifetime"},
        {"store": "Quidco", "item": "Cashback Site - £10 Bonus", "deal_price": "£10", "link": "https://quidco.onelink.me/nKzg/v2f3f7m0", "original_price": "£0", "saving_percent": 100, "type": "cashback", "code": "", "steps": ["Join Quidco", "Earn £5 cashback", "Get £10 (check your referral screen; offers can vary)"], "timeFrame": "After earning £5"},
        {"store": "Rakuten", "item": "Cashback Site - £25 Bonus", "deal_price": "£25", "link": "https://www.rakuten.co.uk/r/ALBERT24541?eeid=28187", "original_price": "£50", "saving_percent": 50, "type": "cashback", "code": "", "steps": ["Join Rakuten", "Spend £50 + VAT", "Get £25"], "timeFrame": "After first purchase"},
        
        # GIFT CARD APPS
        {"store": "Airtime", "item": "Gift Card Cashback - £2 Bonus", "deal_price": "£2", "link": "https://airtimerewards.app.link/6Waa7E1IF1b", "original_price": "£5", "saving_percent": 40, "type": "cashback", "code": "FRJKFXX3", "steps": ["Use code FRJKFXX3", "Spend £5 in 7 days", "Get £2"], "timeFrame": "7 days"},
        {"store": "Cheddar", "item": "Gift Card Cashback - £3 Bonus", "deal_price": "£3", "link": "https://get.cheddar.me/app/FVESBGB", "original_price": "£0", "saving_percent": 100, "type": "cashback", "code": "FVESBGB", "steps": ["Use code FVESBGB", "Earn cashback at retailers"], "timeFrame": "Ongoing"},
        {"store": "Jam Doughnut", "item": "Gift Card Cashback + sign-up bonus", "deal_price": "Sign-up bonus", "link": "https://www.jamdoughnut.com/", "original_price": "£0", "saving_percent": 0, "type": "cashback", "code": "8TGF", "steps": ["Use code 8TGF", "Buy gift cards with cashback"], "timeFrame": "Immediate"},
        {"store": "EverUp", "item": "Gift Card Cashback + referral (you get £5 + coins per valid referral; your friend gets coins)", "deal_price": "£5", "link": "https://everup.onelink.me/9lgD/63eer6au", "original_price": "£0", "saving_percent": 100, "type": "cashback", "code": "", "steps": ["Join EverUp with a friend's link", "Buy gift cards in the app to earn cashback", "Friend gets 10M coins after redeeming £10+ in cashback; the person who referred gets £5 + coins"], "timeFrame": "Ongoing"},
        
        # BUSINESS ACCOUNTS
        {"store": "Tide", "item": "Business Account — £100 after £500 card spend", "deal_price": "£100", "link": "https://api.tide.co/su/kw1VE", "original_price": "£0", "saving_percent": 100, "type": "business", "code": "", "steps": ["Sign up with the referral link", "Complete verification", "Spend £500 on the Tide debit card within 90 days", "£100 bonus, conditions apply"], "timeFrame": "Within 90 days"},
        {"store": "WorldFirst", "item": "Business — £50 after qualifying transfers", "deal_price": "£50", "link": "https://s.worldfirst.com/2TuviC?default_source=WF-Ts00000OCun2&referral_id=WF-Ts00000OCun2&utm_campaign=COE_MGM_UK_2602&utm_date=app&lang=en_GB", "original_price": "£0", "saving_percent": 100, "type": "business", "code": "", "steps": ["Open WorldFirst", "Make US$1,000 or more in qualifying transactions", "Get £50 (check which offer your link gives; terms checked 1 Dec 2026)"], "timeFrame": "Varies"},
        
        # UTILITIES
        {"store": "Octopus Energy", "item": "Switch Energy - £50 Credit", "deal_price": "£50", "link": "https://share.octopus.energy/ocean-quoll-258", "original_price": "£0", "saving_percent": 100, "type": "utilities", "code": "", "steps": ["Switch to Octopus", "Use referral link", "Both get £50"], "timeFrame": "After switch"},
        {"store": "Lebara", "item": "Mobile SIM - Referral Bonus", "deal_price": "Discount", "link": "https://aklam.io/hgY3HOvR", "original_price": "£0", "saving_percent": 20, "type": "utilities", "code": "", "steps": ["Sign up for Lebara", "Get great SIM deals"], "timeFrame": "Immediate"},
        
        # FREEBIES
        {"store": "Costa", "item": "Costa Club — Free Drink + Birthday Treat", "deal_price": "Free", "link": "https://www.costa.co.uk/", "original_price": "£5", "saving_percent": 100, "type": "freebies", "code": "", "steps": ["Join Costa Club", "Collect 10 beans to get a free drink", "Birthday cake reward has conditions — check Costa's terms"], "timeFrame": "Immediate"},
        {"store": "Waitrose", "item": "myWaitrose — Free Coffee Daily", "deal_price": "Free", "link": "https://www.waitrose.com/", "original_price": "£3", "saving_percent": 100, "type": "freebies", "code": "", "steps": ["Join myWaitrose (free)", "One free hot drink a day with your own reusable cup", "Selected self-serve machines only"], "timeFrame": "Daily"},
        
        # MONEY TRANSFER
        {"store": "Wise", "item": "Free Card or Free Transfer", "deal_price": "Free", "link": "https://wise.com/invite/ahpc/albertob1508", "original_price": "£5", "saving_percent": 100, "type": "transfer", "code": "", "steps": ["Sign up for Wise", "Choose the free card or a fee-free first transfer", "Complete the qualifying step"], "timeFrame": "Immediate"},
        
        # CREDIT CARD
        {"store": "AMEX", "item": "Spend £3,000 → £150+", "deal_price": "£150", "link": "https://americanexpress.com/en-gb/referral/platinum-charge?ref=aLBERBf3Ob&XL=MNMNS", "original_price": "£0", "saving_percent": 100, "type": "credit", "code": "", "steps": ["Apply for AMEX", "Spend £3,000 in 3 months", "Get £150"], "timeFrame": "3 months"},
        
        # TRAVEL
        {"store": "TrainPal", "item": "£3 Off Train Tickets", "deal_price": "£3", "link": "https://t.trainpal.com/wUEPLNq", "original_price": "£0", "saving_percent": 100, "type": "travel", "code": "03ba089c$00", "steps": ["Download TrainPal", "Use code 03ba089c$00", "Save on train tickets"], "timeFrame": "Use within 7 days"},
        
        # OTHER REFERRALS
        {"store": "Zilch", "item": "Sign Up → £5 After Setup", "deal_price": "£5", "link": "https://zilch.onelink.me/x8EV/zdehyy8s", "original_price": "£0", "saving_percent": 100, "type": "referral", "code": "", "steps": ["Sign up for Zilch", "Pass the ID check and set up the Zilch card within 30 days", "£5 applied within 10 working days"], "timeFrame": "Up to 10 working days"},
        {"store": "Zopa (Biscuit)", "item": "Open a Biscuit account, 3 card payments → £20 each", "deal_price": "£20", "link": "https://www.zopa.com/mgma?referralCode=4a8afcaad60bd403d93f", "original_price": "£0", "saving_percent": 100, "type": "referral", "code": "", "steps": ["Open a Biscuit bank account with the link", "Make at least 3 card transactions within 30 days", "You both receive £20 within 30 days (reward capped at 10 people)"], "timeFrame": "30 days", "expires": "2027-01-05"},
        {"store": "PensionBee", "item": "Sign Up → £50 in Pension", "deal_price": "£50", "link": "https://www.pensionbee.com/", "original_price": "£0", "saving_percent": 100, "type": "pension", "code": "", "steps": ["Sign up for PensionBee", "Get £50 in your pension"], "timeFrame": "~1 month"},
        {"store": "Barclays", "item": "Switch Account — £150 + £30 a month", "deal_price": "£300", "link": "https://www.barclays.co.uk/current-accounts/switch-offer/", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "category": "bank", "code": "", "steps": ["Open a Barclays Bank Account (new personal sole customers, 18+)", "Start a full CASS switch with 3 active Direct Debits", "Pay in £2,000 within 30 days and make 10 debit card payments a month", "£150 switch reward, then £30 a month for up to 5 months while you keep qualifying"], "badge": "🏦 BANK SWITCH", "effort": "12 min · CASS switch"},
        {"store": "Barclays Premier", "item": "Premier Switch — up to £600", "deal_price": "£600", "link": "https://www.barclays.co.uk/current-accounts/premier-switch-offer/", "original_price": "£0", "saving_percent": 100, "type": "bank_switch", "category": "bank", "code": "", "steps": ["Open a Barclays Premier Current Account in the Barclays app (new customers aged 18+)", "Complete a full CASS switch and move at least 3 active Direct Debits", "Pay in a salary of at least £5,000 and make at least 10 debit card purchases", "£450 first, then £30 a month for 5 months while you keep qualifying"], "badge": "🏦 BANK SWITCH", "effort": "15 min · large deposit needed"},
        {"store": "Co-operative Bank", "item": "Switch Account — £125 + £25 a month for 3 months", "deal_price": "£200", "link": "https://www.co-operativebank.co.uk/products/bank-accounts/switch-offer/", "original_price": "£1,500", "saving_percent": 0, "type": "bank_switch", "category": "bank", "code": "", "expires": "", "steps": ["Full CASS switch to a Standard Current Account or Everyday Extra", "Within 30 days: deposit £1,500, 5 debit card payments, 2 active Direct Debits, register for online or mobile banking (£125)", "Repeat each month for 3 months to earn £25 a month"], "badge": "🏦 BANK SWITCH", "effort": "12 min · CASS switch"},
        {"store": "Monzo", "item": "First Payment — Random Reward", "deal_price": "Varies", "link": "https://monzo.com/", "original_price": "£0", "saving_percent": 0, "type": "referral", "category": "bank", "code": "", "expires": "2026-12-31", "steps": ["Open Monzo account via referral", "Make first card payment in 30 days", "Receive a random reward (value varies)"], "badge": "🏦 BANK REFERRAL", "effort": "3 min · quick win"},
        {"store": "Starling Bank", "item": "Open Account via Referral — £25", "deal_price": "£25", "link": "https://www.starlingbank.com/referral/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "bank", "code": "", "expires": "2026-12-31", "steps": ["Open a Starling account using a referral code", "Set up a Direct Debit within 30 days", "Receive £25"], "badge": "🏦 BANK REFERRAL", "effort": "5 min · sign up"},
        {"store": "Trading212", "item": "Deposit £1 — Share bonus up to £100", "deal_price": "£100", "link": "https://www.trading212.com/", "original_price": "£1", "saving_percent": 99, "type": "invest", "category": "invest", "code": "", "expires": "2026-12-31", "steps": ["Open Trading212 account", "Deposit £1", "Receive random free share worth up to £100"], "badge": "📈 INVEST", "effort": "5 min · £1 deposit"},
        {"store": "InvestEngine", "item": "Invest £100 — £20-£200 Bonus", "deal_price": "£200", "link": "https://investengine.com/", "original_price": "£100", "saving_percent": 50, "type": "invest", "category": "invest", "code": "", "expires": "2026-12-31", "steps": ["Open InvestEngine account", "Invest £100", "Hold for 1 year", "Receive £20-£200 bonus"], "badge": "📈 INVEST", "effort": "7 min · £100 investment"},
        {"store": "Lightyear", "item": "Deposit £100 — Share bonus up to £100", "deal_price": "£100", "link": "https://lightyear.com/", "original_price": "£100", "saving_percent": 0, "type": "invest", "category": "invest", "code": "", "expires": "2026-12-31", "steps": ["Open Lightyear account", "Deposit £100 within 15 days", "Receive a free share or ETF worth £10-£100"], "badge": "📈 INVEST", "effort": "5 min · £100 deposit"},
        {"store": "Raisin UK", "item": "Save £10k — £100 Bonus", "deal_price": "£100", "link": "https://www.raisin.co.uk/", "original_price": "£10000", "saving_percent": 1, "type": "invest", "category": "invest", "code": "", "expires": "2026-12-31", "steps": ["Open your first Raisin account", "Deposit £10,000 or more into a fixed bond of 1 year or longer", "£100 bonus paid within 28 days of the bond starting"], "badge": "📈 SAVINGS BONUS", "effort": "10 min · £10k needed"},
        {"store": "PensionBee", "item": "Sign Up — £50 in Pension", "deal_price": "£50", "link": "https://www.pensionbee.com/", "original_price": "£0", "saving_percent": 100, "type": "pension", "category": "invest", "code": "", "expires": "2026-12-31", "steps": ["Sign up to PensionBee", "Transfer or open pension", "Receive £50 in your pension"], "badge": "🏦 PENSION", "effort": "8 min · pension transfer"},
        {"store": "EDF Energy", "item": "Switch Energy — Friend £75, Referrer £100", "deal_price": "£75", "link": "https://www.edfenergy.com/refer-a-friend", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2027-01-05", "steps": ["Find a current EDF referral on Referral Hunter (r/ReferralHunterUK) or EDF's own site", "Switch via that referral", "Friend gets £75, referrer gets £100 (offer runs to 5 Jan 2027)"], "badge": "⚡ UTILITIES", "effort": "5 min · energy switch"},
        {"store": "Eon Next", "item": "Switch Energy — £50 Voucher", "deal_price": "£50", "link": "https://www.eonnext.com/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Get Eon Next quote", "Switch via referral link", "Receive £50 voucher after switch"], "badge": "⚡ UTILITIES", "effort": "5 min · energy switch"},
        {"store": "Good Energy", "item": "Switch to Renewable — £50 Credit", "deal_price": "£50", "link": "https://www.goodenergy.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Get Good Energy quote", "Switch via referral", "Receive £50 credit"], "badge": "⚡ GREEN ENERGY", "effort": "5 min · energy switch"},
        {"store": "So Energy", "item": "Switch Energy — £50 Credit", "deal_price": "£50", "link": "https://so.energy/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Get So Energy quote", "Switch via referral", "Both get £50 credit"], "badge": "⚡ UTILITIES", "effort": "5 min · energy switch"},
        {"store": "Fuse Energy", "item": "Switch Energy — Bill Credit (amount shown in app)", "deal_price": "Varies", "link": "https://www.fuseenergy.com/blog/refer", "original_price": "£0", "saving_percent": 0, "type": "utilities", "category": "utilities", "code": "", "expires": "", "steps": ["Get a Fuse quote on their own site", "Get a referral code from an existing Fuse customer and enter it during sign-up", "Switch and pay your first bill on time", "Referral reward is bill credit; the amount is shown in the app"], "badge": "⚡ ENERGY", "effort": "10 min · energy switch"},
        {"store": "Scottish Power", "item": "Switch Energy — £60 Credit Each (dual fuel)", "deal_price": "£60", "link": "https://www.scottishpower.co.uk/referral-offer", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "", "steps": ["Use a friend's ScottishPower referral link to get a quote", "Switch gas + electricity (£30 each for single fuel)", "Stay on supply 28 days", "£60 credit each applied to both accounts"], "badge": "⚡ ENERGY", "effort": "10 min · energy switch"},
        {"store": "OakNorth Bank", "item": "Save £2,000+ — £30 Each", "deal_price": "£30", "link": "https://oaknorth.co.uk/personal-savings/refer-a-friend/", "original_price": "£2000", "saving_percent": 2, "type": "bank", "category": "bank", "code": "", "expires": "", "steps": ["Open an OakNorth Personal Savings account via a friend's referral", "Fund £2,000+ within 14 days of opening", "Keep £2,000+ for 30 consecutive days", "£30 each paid within 60 days; +£10 each for a second account in 90 days"], "badge": "🏦 SAVINGS", "effort": "15 min · £2k needed"},
        {"store": "Sky", "item": "Broadband/TV — £100 Voucher", "deal_price": "£100", "link": "https://www.sky.com/refer-a-friend", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Sky via referral", "Choose broadband or TV package", "Receive £100 voucher after activation"], "badge": "📺 BROADBAND", "effort": "10 min · contract signup"},
        {"store": "Virgin Media", "item": "Broadband — £50 Cash", "deal_price": "£50", "link": "https://www.virginmedia.com/broadband", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Virgin Media via referral", "Choose broadband package", "Receive £50 cash after activation"], "badge": "📺 BROADBAND", "effort": "10 min · contract signup"},
        {"store": "TalkTalk", "item": "Broadband — £50 Amazon Voucher", "deal_price": "£50", "link": "https://www.talktalk.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Sign up to TalkTalk via referral", "Choose broadband package", "Receive £50 Amazon voucher"], "badge": "📺 BROADBAND", "effort": "10 min · contract signup"},
        {"store": "Community Fibre", "item": "Broadband — up to £100 Voucher", "deal_price": "£100", "link": "https://www.communityfibre.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Check availability in your area", "Sign up via referral", "Receive £50-£100 Amazon voucher"], "badge": "📺 BROADBAND", "effort": "10 min · contract signup"},
        {"store": "YouFibre", "item": "Broadband — Up to £100 Cash Each", "deal_price": "Up to £100", "link": "https://www.youfibre.com/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Check YouFibre availability", "Sign up via referral", "Up to £100 cash for both sides"], "badge": "📺 BROADBAND", "effort": "10 min · contract signup"},
        {"store": "Hyperoptic", "item": "Broadband — £25-£75 Voucher Each", "deal_price": "£25-£75", "link": "https://www.hyperoptic.com/", "original_price": "£0", "saving_percent": 100, "type": "utilities", "category": "utilities", "code": "", "expires": "2026-12-31", "steps": ["Check Hyperoptic availability", "Sign up via referral", "£25-£75 voucher each (Amazon, John Lewis or Tesco, by package and term)"], "badge": "📺 BROADBAND", "effort": "10 min · contract signup"},
        {"store": "VOXI", "item": "Sign Up — £10-£20 Voucher", "deal_price": "£20", "link": "https://www.voxi.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "mobile", "code": "", "expires": "2026-12-31", "steps": ["Sign up to VOXI via referral", "Make 2 payments", "Receive Amazon/JustEat voucher"], "badge": "📱 MOBILE", "effort": "3 min · SIM signup"},
        {"store": "Giffgaff", "item": "Sign Up — £5 Credit", "deal_price": "£5", "link": "https://www.giffgaff.com/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "mobile", "code": "", "expires": "2026-12-31", "steps": ["Order SIM via referral link", "Activate SIM", "Get £5 credit"], "badge": "📱 MOBILE", "effort": "2 min · free SIM"},
        {"store": "Three Mobile", "item": "New Contract — Up to £80 Cashback", "deal_price": "Up to £80", "link": "https://www.three.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "mobile", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Three via referral", "Take out new contract", "Up to £80 cashback; the referrer chooses how it is split"], "badge": "📱 MOBILE", "effort": "5 min · contract signup"},
        {"store": "Vodafone", "item": "New Contract — Up to £50 Cash Each", "deal_price": "Up to £50", "link": "https://www.vodafone.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "mobile", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Vodafone via referral", "Take out new contract", "Up to £50 cash for each side"], "badge": "📱 MOBILE", "effort": "5 min · contract signup"},
        {"store": "YouGov", "item": "Surveys — up to £13/month", "deal_price": "£13", "link": "https://yougov.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "earn", "category": "earn", "code": "", "expires": "2026-12-31", "steps": ["Sign up to YouGov", "Complete profile surveys", "Share bank data for extra points", "Redeem points for cash"], "badge": "💰 EARN", "effort": "Ongoing · surveys"},
        {"store": "Cashback.co.uk", "item": "Complete Tasks — £5 Welcome Bonus", "deal_price": "£5", "link": "https://www.cashback.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "earn", "category": "earn", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Cashback.co.uk", "Complete 10 task levels", "£5 welcome bonus (per its terms, checked 1 Dec 2026)"], "badge": "💰 EARN", "effort": "Varies · task completion"},
        {"store": "Custard", "item": "Sign Up — £1 Bonus", "deal_price": "£1", "link": "https://www.custard.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "earn", "category": "earn", "code": "", "expires": "2026-12-31", "steps": ["Download Custard app", "Sign up via referral", "Receive £1 bonus instantly"], "badge": "💰 EARN", "effort": "2 min · quick win"},
        {"store": "Measure (MSR)", "item": "Data Sharing — £10/month", "deal_price": "£10", "link": "https://themsr.app/", "original_price": "£0", "saving_percent": 100, "type": "earn", "category": "earn", "code": "", "expires": "2026-12-31", "steps": ["Download Measure app", "Complete digital tasks", "Share anonymised data", "Earn up to £10 per month"], "badge": "💰 EARN", "effort": "Ongoing · passive"},
        {"store": "Ribbon", "item": "Pay Rent — £10 Bonus", "deal_price": "£10", "link": "https://www.ribbonrewards.io/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "earn", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Ribbon", "Pay your rent through the app", "Receive £10 bonus after first payment"], "badge": "💰 EARN", "effort": "5 min · renters only"},
        {"store": "Gousto", "item": "65% off First Box", "deal_price": "£25", "link": "https://www.gousto.co.uk/", "original_price": "£0", "saving_percent": 65, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Gousto via referral", "Choose your first recipe box", "Get 65% discount on first box", "Remember to cancel if not keeping"], "badge": "🍽️ FOOD", "effort": "3 min · subscription"},
        {"store": "Hello Fresh", "item": "70% off First Box", "deal_price": "£20", "link": "https://www.hellofresh.co.uk/", "original_price": "£0", "saving_percent": 70, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Sign up to HelloFresh via referral", "Choose your first recipe box", "Get 70% off (min £10 spend)", "Cancel if not keeping"], "badge": "🍽️ FOOD", "effort": "3 min · subscription"},
        {"store": "Caffe Nero", "item": "Free Coffee on First Purchase", "deal_price": "£4", "link": "https://www.caffenero.com/uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Download Caffe Nero app", "Sign up via referral", "Make first app purchase", "Receive free coffee voucher"], "badge": "☕ FREEBIE", "effort": "2 min · quick win"},
        {"store": "Uber Eats", "item": "£10 off First Order", "deal_price": "£10", "link": "https://www.ubereats.com/gb", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Uber Eats via referral", "Place first order (min £15)", "£10 discount applied automatically"], "badge": "🍔 FOOD", "effort": "2 min · order food"},
        {"store": "Deliveroo", "item": "£10 off First 4 Orders", "deal_price": "£10", "link": "https://www.deliveroo.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Deliveroo via referral", "Place first order", "Get £10 off across 4 orders"], "badge": "🍔 FOOD", "effort": "2 min · order food"},
        {"store": "Expedia", "item": "£25 off £200+ Hotel Booking", "deal_price": "£25", "link": "https://www.expedia.co.uk/", "original_price": "£200", "saving_percent": 12, "type": "referral", "category": "travel", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Expedia via referral", "Book a hotel (min £200 spend)", "£25 discount applied"], "badge": "✈️ TRAVEL", "effort": "2 min · book hotel"},
        {"store": "Currensea", "item": "5 FX Spends — £15 Bonus", "deal_price": "£15", "link": "https://www.currensea.com/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "travel", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Currensea", "Make 5 transactions abroad within 12 months", "Receive £15 bonus"], "badge": "✈️ TRAVEL", "effort": "5 min · travel card"},
        {"store": "Remitly", "item": "First Transfer — £10 Discount", "deal_price": "£10", "link": "https://www.remitly.com/gb/en/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "travel", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Remitly via referral", "Make first money transfer", "Receive £10 discount and special rate"], "badge": "💸 TRANSFER", "effort": "3 min · send money"},
        {"store": "WorldRemit", "item": "First 3 Transfers — Reduced Cost (code 3FORYOU)", "deal_price": "Discount", "link": "https://www.worldremit.com/en/", "original_price": "£0", "saving_percent": 0, "type": "referral", "category": "travel", "code": "3FORYOU", "expires": "2026-12-31", "steps": ["Sign up to WorldRemit", "Enter code 3FORYOU", "Reduced cost on your first 3 transfers (fees still apply)"], "badge": "💸 TRANSFER", "effort": "3 min · send money"},
        {"store": "Vitality", "item": "New Insurance — £100 Voucher", "deal_price": "£100", "link": "https://www.vitality.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "business", "code": "", "expires": "2026-12-31", "steps": ["Get Vitality insurance quote", "Take out new policy via referral", "Voucher paid after the friend's third monthly premium"], "badge": "💼 INSURANCE", "effort": "15 min · insurance policy"},
        {"store": "GoHenry", "item": "Sign Up — £20 Bonus", "deal_price": "£20", "link": "https://www.gohenry.com/uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "freebie", "code": "AFFBSWR215", "expires": "2026-12-31", "steps": ["Sign up to GoHenry", "Use code AFFBSWR215", "Receive £20 bonus"], "badge": "👨‍👩‍👧 FAMILY", "effort": "3 min · sign up"},
        {"store": "Rooster Money", "item": "Open Account — £20 Each", "deal_price": "£20", "link": "https://www.roostermoney.com/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Open a Rooster Money account via referral", "Requires a paid Rooster Card subscription", "£20 to both sides"], "badge": "👨‍👩‍👧 FAMILY", "effort": "3 min · sign up"},
        {"store": "Klarna", "item": "Refer Friend — £10 Discount", "deal_price": "£10", "link": "https://www.klarna.com/uk/", "original_price": "£60", "saving_percent": 17, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Share Klarna referral link", "Friend signs up and spends £60", "Both receive £10 discount"], "badge": "🛍️ SHOPPING", "effort": "2 min · refer a friend"},
        {"store": "Clearpay", "item": "First Purchase — £10 Off £50+", "deal_price": "£10 off", "link": "https://www.clearpay.co.uk/", "original_price": "£0", "saving_percent": 100, "type": "referral", "category": "freebie", "code": "", "expires": "2026-12-31", "steps": ["Sign up to Clearpay via referral", "Make a first purchase of £50 or more", "£10 off applied"], "badge": "🛍️ SHOPPING", "effort": "2 min · sign up"},
        {"store": "Tembo", "item": "Save £500+ — Random Bonus (usually £10)", "deal_price": "Varies", "link": "https://www.tembo.co/", "type": "invest", "category": "invest", "badge": "📈 SAVINGS BONUS", "effort": "10 min · £500 deposit", "expires": "2026-12-31", "steps": ["Open Tembo account via referral", "Deposit £500 or more within 30 days", "Random bonus: usually £10, up to £1,000 in rare cases, paid in ~6 weeks"], "original_price": "£500", "saving_percent": 20},
        {"store": "Penfold", "item": "Pension Refer — £25 Each", "deal_price": "£25", "link": "https://getpenfold.com/refer-a-friend", "type": "pension", "category": "invest", "badge": "🏦 PENSION", "effort": "5 min · refer a friend", "expires": "2026-12-31", "steps": ["Sign up to Penfold", "Refer a friend", "Both get £25"], "original_price": "£0", "saving_percent": 100},
        {"store": "AJ Bell", "item": "Refer Friend — £100 Gift Card Each", "deal_price": "£100", "link": "https://www.ajbell.co.uk/", "type": "invest", "category": "invest", "badge": "📈 INVEST", "effort": "10 min · investment needed", "expires": "2026-12-31", "steps": ["Open AJ Bell account via referral", "Invest £10,000 or more within 120 days", "Both get £100 Amazon gift card"], "original_price": "£0", "saving_percent": 100},
        {"store": "Fidelity", "item": "Refer a Friend — £150 Amazon Gift Card Each (friend invests £7,000+)", "deal_price": "£150", "link": "https://www.fidelity.co.uk/", "type": "invest", "category": "invest", "badge": "📈 HIGH VALUE INVEST", "effort": "15 min · large investment needed", "expires": "2026-12-31", "steps": ["Friend opens a Fidelity ISA, SIPP or Investment Account", "Friend invests at least £7,000", "Both get a £150 Amazon gift card"], "original_price": "£7000", "saving_percent": 2},
        {"store": "Yonder", "item": "Sign Up — 1 Extra Month of Membership", "deal_price": "1 extra month", "link": "https://www.yonder.co.uk/", "type": "referral", "category": "cashback", "badge": "💳 CASHBACK CARD", "effort": "3 min · first spend", "expires": "2026-12-31", "steps": ["Sign up to Yonder via referral", "Get 1 extra month of membership added", "Points depend on spend and membership tier"], "original_price": "£0", "saving_percent": 0},
        {"store": "XE Money Transfer", "item": "Refer Friend — Up to £25 Mastercard Gift Card", "deal_price": "Up to £25", "link": "https://www.xe.com/", "type": "referral", "category": "travel", "badge": "💸 TRANSFER", "effort": "3 min · refer a friend", "expires": "2026-12-31", "steps": ["Sign up to XE via referral", "Make £1,000 or more in transfers", "Up to £25 Mastercard gift card"], "original_price": "£0", "saving_percent": 100},
    ]
    return offers

def scrape_reddit_beermoneyuk():
    import re
    deals = []
    headers = {
        "User-Agent": "MoneyHuntersUK/1.0 (contact: hello@moneyhunters.co.uk)"
    }
    seen_ids = set()
    endpoints = [
        "https://www.reddit.com/r/beermoneyuk/hot.json?limit=50",
        "https://www.reddit.com/r/beermoneyuk/new.json?limit=50",
        "https://www.reddit.com/r/beermoneyuk/search.json?q=referral+%C2%A3&sort=new&limit=25",
        "https://www.reddit.com/r/beermoneyuk/search.json?q=bank+switch&sort=new&limit=25",
    ]
    
    for url in endpoints:
        try:
            r = requests.get(url, headers=headers, timeout=15)
            if r.status_code != 200:
                continue
            posts = r.json()["data"]["children"]
            for post in posts:
                d = post["data"]
                pid = d.get("id","")
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                title = d.get("title","")
                body = d.get("selftext","")
                score = d.get("score", 0)
                flair = d.get("link_flair_text","") or ""
                
                # Lower threshold for new posts
                min_score = 1 if "new.json" in url else 3
                if score < min_score:
                    continue
                
                # Check if this is a megathread/guide post
                is_megathread = ("megathread" in title.lower() or 
                                "guide" in title.lower() or 
                                "guide" in flair.lower())
                
                if is_megathread:
                    # Parse structured megathread content
                    megathread_deals = parse_megathread_content(title, body)
                    deals.extend(megathread_deals)
                else:
                    # Regular post processing (existing logic)
                    if "£" not in title and "£" not in body:
                        continue
                    amounts = re.findall(
                        r'£(\d+(?:\.\d{2})?)', title+" "+body)
                    reward = f"£{amounts[0]}" if amounts else "Bonus"
                    code_match = re.search(
                        r'(?:code|referral)[:\s]+([A-Z0-9]{4,15})',
                        title + " " + body, re.IGNORECASE)
                    code = code_match.group(1) if code_match else ""
                    permalink = "https://reddit.com" + d.get("permalink", "")
                    link = d.get("url", permalink)
                    deals.append({
                        "store": title[:40],
                        "item": title[:80],
                        "deal_price": reward,
                        "link": link if link.startswith("http") else permalink,
                        "original_price": "£0",
                        "saving_percent": 100,
                        "type": "scraped_reddit",
                        "code": code,
                        "steps": ["Read the Reddit post for full details",
                                  "Follow the referral link",
                                  "Complete the required steps"],
                        "timeFrame": "Varies",
                        "source": "r/beermoneyuk",
                        "reddit_score": score,
                        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    })
        except Exception as e:
            print(f"Reddit endpoint {url} failed: {e}")
            continue
    
    print(f"Reddit: found {len(deals)} deals")
    return deals


def parse_megathread_content(title, body):
    """Parse structured megathread posts to extract individual offers"""
    import re
    deals = []
    
    # Split body into lines
    lines = body.split('\n')
    
    # Patterns for identifying offer lines
    list_item_pattern = re.compile(r'^[•\-\*]\s+(.*)', re.IGNORECASE)
    numbered_item_pattern = re.compile(r'^\d+[\.\)]\s+(.*)', re.IGNORECASE)
    bold_section_pattern = re.compile(r'\*\*(.*?)\*\*', re.IGNORECASE)
    
    current_category = "other"
    category_keywords = {
        "bank_switch": ["bank", "switch", "lloyds", "chase", "monzo", "revolut", 
                       "first direct", "halifax", "natwest", "nationwide", 
                       "barclays", "santander", "tsb", "co-operative"],
        "investment": ["invest", "share", "freetrade", "robinhood", "plum", 
                      "webull", "wealthify", "moneybox", "pension", "stocks"],
        "cashback": ["cashback", "topcashback", "quidco", "rakuten", "airtime", 
                    "cheddar", "jam doughnut", "everup", "gift card"],
        "utilities": ["energy", "octopus", "lebara", "sim", "mobile", "utility"],
        "travel": ["train", "travel", "trainpal", "flight", "hotel"],
        "business": ["business", "tide", "worldfirst", "account"],
        "freebies": ["free", "costa", "waitrose", "coffee", "cake"]
    }
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # Skip paragraphs and guides (lines that are too long or contain explanations)
        if len(line) > 200 or ":" in line and "http" not in line:
            continue
        
        # Check if line is a list item
        list_match = list_item_pattern.match(line)
        numbered_match = numbered_item_pattern.match(line)
        
        if not list_match and not numbered_match:
            continue
        
        # Extract the offer text
        offer_text = list_match.group(1) if list_match else numbered_match.group(1)
        
        # Identify offer name (look for bold text or first few words before £)
        offer_name = ""
        bold_match = bold_section_pattern.search(offer_text)
        if bold_match:
            offer_name = bold_match.group(1).strip()
        else:
            # Take first 3-5 words as offer name
            words = offer_text.split()
            if len(words) > 5:
                offer_name = " ".join(words[:5])
            else:
                offer_name = offer_text
        
        # Extract first valid £ value (not highest)
        amounts = re.findall(r'£(\d+(?:\.\d{2})?)', offer_text)
        if not amounts:
            continue
        
        # Filter unrealistic totals (ignore combined earnings like £1450+)
        valid_amounts = []
        for amount in amounts:
            try:
                amount_float = float(amount)
                # Skip unrealistic totals (combined earnings)
                if amount_float > 1000:
                    continue
                # Skip very small amounts (likely not main reward)
                if amount_float < 5:
                    continue
                valid_amounts.append(amount_float)
            except ValueError:
                continue
        
        if not valid_amounts:
            continue
        
        # Take the first valid amount (not the highest)
        reward_amount = valid_amounts[0]
        reward = f"£{reward_amount:.2f}"
        
        # Determine category
        category = "other"
        offer_lower = offer_text.lower()
        for cat, keywords in category_keywords.items():
            if any(keyword in offer_lower for keyword in keywords):
                category = cat
                break
        
        # Extract link if present
        link_match = re.search(r'https?://[^\s\)]+', offer_text)
        link = link_match.group(0) if link_match else ""
        
        # Create deal object
        deal = {
            "store": offer_name[:40],
            "item": offer_text[:80],
            "deal_price": reward,
            "link": link,
            "original_price": "£0",
            "saving_percent": 100,
            "type": "scraped_reddit",
            "code": "",
            "steps": ["Read the Reddit post for full details",
                      "Follow the referral link",
                      "Complete the required steps"],
            "timeFrame": "Varies",
            "source": "r/beermoneyuk",
            "reddit_score": 0,  # Will be set by parent function
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "category": category
        }
        
        deals.append(deal)
    
    return deals

def scrape_mse_rss():
    """Scrape MoneySavingExpert RSS feed for deals"""
    deals = []
    keywords = ["switch", "bonus", "cashback", "referral",
                "free", "reward", "sign up", "bank", "£"]
    try:
        # Try direct RSS with proper headers first
        url = "https://www.moneysavingexpert.com/rss/deals/"
        headers = {
            "User-Agent": "MoneyHuntersUK/1.0 (contact: hello@moneyhunters.co.uk)",
            "Accept": "application/rss+xml, application/xml, text/xml, */*"
        }
        r = requests.get(url, headers=headers, timeout=15)
        print(f"MSE direct RSS status: {r.status_code}")
        
        if r.status_code == 200:
            # Parse XML directly
            import xml.etree.ElementTree as ET
            root = ET.fromstring(r.content)
            items = root.findall(".//item")
        else:
            # Fallback to feedburner URL which might be more accessible
            print("Trying Feedburner fallback...")
            url = "https://feeds.feedburner.com/MseDeals"
            r = requests.get(url, headers=headers, timeout=15)
            print(f"MSE Feedburner status: {r.status_code}")
            if r.status_code != 200:
                print("MSE RSS unavailable")
                return []
            root = ET.fromstring(r.content)
            items = root.findall(".//item")
        
        for item in items:
            title_elem = item.find("title")
            link_elem = item.find("link")
            desc_elem = item.find("description")
            
            title = title_elem.text if title_elem is not None else ""
            link = link_elem.text if link_elem is not None else ""
            desc = desc_elem.text if desc_elem is not None else ""
            
            combined = (title + " " + desc).lower()
            if not any(kw in combined for kw in keywords):
                continue
            amounts = re.findall(
                r'£(\d+(?:\.\d{2})?)', title + " " + desc)
            reward = f"£{amounts[0]}" if amounts else "Deal"
            deals.append({
                "store": title[:40],
                "item": title[:80],
                "deal_price": reward,
                "link": link,
                "original_price": "£0",
                "saving_percent": 100,
                "type": "scraped_mse",
                "code": "",
                "steps": ["Read the full MSE article",
                          "Follow the deal link"],
                "timeFrame": "Check article",
                "source": "MoneySavingExpert",
                "last_updated": datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S")
            })
        print(f"MSE: found {len(deals)} deals")
        return deals
    except Exception as e:
        print(f"MSE scrape failed: {e}")
        return []

def scrape_google_news_deals():
    import xml.etree.ElementTree as ET
    import re
    deals = []
    queries = [
        "UK bank switch bonus referral 2026",
        "UK cashback free share bonus offer 2026"
    ]
    
    action_words = ["switch", "referral", "cashback", "bonus", 
                    "free share", "sign up", "refer", "open account"]
    noise_words = ["opinion", "analysis", "podcast", "explainer",
                   "what is", "how does", "history of", "review of",
                   "results", "earnings", "profits", "shares fall",
                   "shares rise", "stock", "market"]
    
    for query in queries:
        try:
            q = query.replace(" ", "+")
            url = (
                "https://news.google.com/rss/search"
                f"?q={q}&hl=en-GB&gl=GB&ceid=GB:en"
            )
            r = requests.get(url, timeout=15)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
            items = root.findall(".//item")
            
            item_count = 0
            for item in items:
                if item_count >= 10:  # Limit to 10 results per query
                    break
                    
                title = item.findtext("title","")
                link = item.findtext("link","")
                desc = item.findtext("description","")
                combined = (title+" "+desc).lower()
                
                # Must contain £ symbol with a number
                if not re.search(r'£\d+(?:\.\d{2})?', combined):
                    continue
                
                # Must contain at least one action word
                if not any(action in combined for action in action_words):
                    continue
                
                # Must NOT contain noise words
                if any(noise in combined for noise in noise_words):
                    continue
                
                # Extract reward amount
                amounts = re.findall(r'£(\d+(?:\.\d{2})?)', title+" "+desc)
                if not amounts:
                    continue
                
                # Minimum reward filter: only include if reward >= £5
                try:
                    reward_amount = float(amounts[0])
                    if reward_amount < 5:
                        continue
                except ValueError:
                    continue
                
                reward = f"£{amounts[0]}"
                
                deals.append({
                    "store": title[:40],
                    "item": title[:80],
                    "deal_price": reward,
                    "link": link,
                    "original_price": "£0",
                    "saving_percent": 100,
                    "type": "scraped_mse",
                    "code": "",
                    "steps": [
                        "Read the full article",
                        "Follow the deal link",
                        "Complete required steps"
                    ],
                    "timeFrame": "Check article",
                    "source": "Google News",
                    "last_updated": datetime.now()
                        .strftime("%Y-%m-%d %H:%M:%S")
                })
                item_count += 1
                
            time.sleep(1)
        except Exception as e:
            print(f"Google News query failed: {e}")
    print(f"Google News: found {len(deals)} deals")
    return deals

def scrape_hotukdeals():
    from bs4 import BeautifulSoup
    import re
    deals = []
    urls = [
        "https://www.hotukdeals.com/search?q=bank+switch",
        "https://www.hotukdeals.com/search?q=cashback+referral"
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    for url in urls:
        try:
            r = requests.get(url, headers=headers, timeout=15)
            print(f"HotUKDeals {url[-20:]}: {r.status_code}")
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.content, 'html.parser')
            # Find deal articles
            articles = soup.find_all('article', limit=20)
            for article in articles:
                title_el = article.find(['h2','h3','a'])
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                link_el = article.find('a', href=True)
                link = link_el['href'] if link_el else url
                if not link.startswith('http'):
                    link = 'https://www.hotukdeals.com' + link
                combined = title.lower()
                keywords = ["switch","cashback","referral",
                           "bonus","free","bank","£","reward"]
                if not any(k in combined for k in keywords):
                    continue
                amounts = re.findall(
                    r'£(\d+(?:\.\d{2})?)', title)
                reward = f"£{amounts[0]}" if amounts else "Deal"
                if not amounts:
                    continue
                deals.append({
                    "store": title[:40],
                    "item": title[:80],
                    "deal_price": reward,
                    "link": link,
                    "original_price": "£0",
                    "saving_percent": 100,
                    "type": "scraped_hotukdeals",
                    "code": "",
                    "steps": [
                        "Check the HotUKDeals post",
                        "Follow the deal link",
                        "Complete required steps"
                    ],
                    "timeFrame": "Check post",
                    "source": "HotUKDeals",
                    "last_updated": datetime.now()
                        .strftime("%Y-%m-%d %H:%M:%S")
                })
            time.sleep(2)
        except Exception as e:
            print(f"HotUKDeals failed: {e}")
            continue
    # Deduplicate
    seen = set()
    unique = []
    for d in deals:
        key = d["store"][:20].lower()
        if key not in seen:
            seen.add(key)
            unique.append(d)
    print(f"HotUKDeals: found {len(unique)} deals")
    return unique


def scrape_megalist():
    import re
    deals = []
    headers = {
        "User-Agent": "MoneyHuntersUK/1.0 "
                      "(contact: hello@moneyhunters.co.uk)"
    }
    megalist_url = (
        "https://www.reddit.com/r/beermoneyuk/comments/"
        "1wv3eo7/the_big_list_of_offers_shared_on_"
        "beermoneyuk/.json"
    )
    
    # Stores already in our manual offers - skip these
    SKIP_STORES = {
        'lloyds','chase','natwest','first direct',
        'firstdirect','halifax','santander','barclays',
        'monzo','revolut','starling','hsbc','zopa',
        'freetrade','robinhood','webull','wealthify',
        'wealthyhood','plum','moneybox','pensionbee',
        'ig ','aj bell','fidelity','topcashback',
        'quidco','rakuten','airtime','cheddar',
        'jam doughnut','everup','tide','worldfirst',
        'amex','american express','wise','octopus',
        'trainpal','lebara','avios','curve','zilch',
        'freecash','swagbucks','gemsloot',
        'bank of scotland','capital on tap',
        'mettle','barclays business','park christmas',
    }
    
    def is_manual_offer(name):
        n = name.lower().strip()
        return any(s in n or n in s 
                   for s in SKIP_STORES)
    
    try:
        time.sleep(5)  # reddit rate limits fast
        rss_url = megalist_url.replace("/.json", "/.rss")
        r = requests.get(
            rss_url, headers=headers, timeout=20)
        print(f"Megalist status: {r.status_code}")
        if r.status_code != 200:
            # The pinned post can be replaced by a newer megalist post.
            # Find the current one through the subreddit search feed.
            import xml.etree.ElementTree as _ET
            try:
                time.sleep(3)
                sr = requests.get(
                    "https://www.reddit.com/r/beermoneyuk/search.rss"
                    "?q=big+list+of+offers&restrict_sr=1&sort=new",
                    headers=headers, timeout=20)
                print(f"Megalist search status: {sr.status_code}")
                if sr.status_code != 200:
                    return []
                ns0 = {'a': 'http://www.w3.org/2005/Atom'}
                link = None
                for e in _ET.fromstring(sr.content).findall('a:entry', ns0):
                    title = (e.findtext('a:title', '', ns0) or '').lower()
                    if 'big list' in title and 'offers' in title:
                        le = e.find('a:link', ns0)
                        link = le.get('href') if le is not None else None
                        break
                if not link:
                    print("Megalist: current post not found")
                    return []
                time.sleep(3)
                r = requests.get(link.rstrip('/') + '/.rss',
                                 headers=headers, timeout=20)
                print(f"Megalist (discovered post) status: {r.status_code}")
                if r.status_code != 200:
                    return []
            except Exception as e:
                print(f"Megalist discovery failed: {e}")
                return []
        
        # Parse the Atom feed entry (reddit blocks .json now)
        import xml.etree.ElementTree as ET
        import html as html_mod
        ns = {'a': 'http://www.w3.org/2005/Atom'}
        root = ET.fromstring(r.content)
        entries = root.findall('a:entry', ns)
        if not entries:
            print("Megalist: no entries in feed")
            return []
        raw_html = html_mod.unescape(
            entries[0].findtext('a:content', '', ns))
        body = re.sub(r'<[^>]+>', '\n', raw_html)
        
        print(f"Megalist body length: {len(body)} chars")
        
        # Parse structured format: **[Name](url)**
        # followed by bullet: * description with £amount
        pattern = re.compile(
            r'\*\*\[([^\]]+)\]\(([^\)]+)\)\*\*'
            r'[^\n]*\n\s+\*\s+([^\n]+)',
            re.MULTILINE
        )
        
        matches = pattern.findall(body)
        print(f"Megalist raw matches: {len(matches)}")
        
        # October 2026 format: plain "Name" line followed by
        # a "Sign up ... get £X" line (no markdown links)
        if not matches:
            lines = [l.strip() for l in body.split('\n') if l.strip()]
            # annotation-only lines (BOOSTED / UPDATED / Clear) are not
            # stores; drop them so they cannot become fake deal names
            annotations = {'boosted', 'updated', 'clear', 'expired', 'new'}
            lines = [
                l for l in lines
                if l.lower().rstrip('!') not in annotations
            ]
            for i in range(len(lines) - 1):
                name, desc = lines[i], lines[i + 1]
                nl, dl = name.lower(), desc.lower()
                if (len(name) > 45 or not name or '\u00a3' in name
                        or nl.startswith(('http', 'section', 'note:',
                                          'capital', 'updated', 'boosted',
                                          'clear', 'expired', '\u00a3'))):
                    continue
                if ('\u00a3' not in desc or not any(w in dl for w in [
                        'sign', 'open', 'get ', 'switch', 'refer',
                        'save', 'invest', 'deposit', 'spend'])):
                    continue
                from urllib.parse import quote as _q
                search_url = (
                    "https://www.reddit.com/r/beermoneyuk/search/?q="
                    + _q(name) + "&restrict_sr=1&sort=new")
                matches.append((name, search_url, desc))
            print(f"Megalist fallback matches: {len(matches)}")
        
        seen = set()
        
        for name, url, desc in matches:
            name = name.strip()
            url = url.strip()
            desc = desc.strip()
            
            # Skip if in our manual offers
            if is_manual_offer(name):
                continue
            
            # Skip if no £ in description
            if '£' not in desc:
                continue
            
            # Extract reward amount
            amounts = re.findall(
                r'£(\d+(?:\.\d{2})?)', desc)
            if not amounts:
                continue
            
            # Get the reward (not deposit)
            # Use max amount up to £500
            valid = [float(a) for a in amounts 
                    if float(a) <= 500]
            if not valid:
                continue
            # Use LAST amount mentioned - usually the reward
            # not the deposit amount
            reward = valid[-1]
            # But if last amount is less than £5 
            # use the largest that is <= £200
            if reward < 5:
                affordable = [a for a in valid if a <= 200]
                if not affordable:
                    continue
                reward = max(affordable)
            
            # Skip if reddit search link 
            # (no direct offer URL)
            # Use reddit search URL as fallback
            # but prefer direct links
            offer_url = url
            
            # Deduplicate by store name
            key = name.lower()[:12]
            if key in seen:
                continue
            seen.add(key)
            
            # Determine category
            desc_lower = (name + ' ' + desc).lower()
            if any(w in desc_lower for w in [
                'bank','switch','current account',
                'account','cass'
            ]):
                category = 'bank'
            elif any(w in desc_lower for w in [
                'invest','share','stock','isa',
                'pension','fund','portfolio'
            ]):
                category = 'invest'
            elif any(w in desc_lower for w in [
                'cashback','gift card','voucher'
            ]):
                category = 'cashback'
            elif any(w in desc_lower for w in [
                'broadband','mobile','energy',
                'fibre','tv','sim'
            ]):
                category = 'utilities'
            elif any(w in desc_lower for w in [
                'business','ltd','company'
            ]):
                category = 'business'
            elif any(w in desc_lower for w in [
                'transfer','send money','abroad'
            ]):
                category = 'travel'
            else:
                category = 'freebie'
            
            deals.append({
                "store": name[:40],
                "item": desc[:80],
                "deal_price": f"£{reward:.0f}",
                "link": offer_url,
                "original_price": "£0",
                "saving_percent": 100,
                "type": "megalist",
                "category": category,
                "code": "",
                "steps": [
                    "Check the BeermoneyUK megalist",
                    "Follow the offer link",
                    "Complete required steps"
                ],
                "timeFrame": "Varies",
                "source": "BeermoneyUK Megalist",
                "last_updated": datetime.now()
                    .strftime("%Y-%m-%d %H:%M:%S")
            })
        
        print(f"Megalist: found {len(deals)} deals")
        return deals
        
    except Exception as e:
        print(f"Megalist failed: {e}")
        return []


def scrape_scrimpr():
    from bs4 import BeautifulSoup
    import re
    deals = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0;"
                      " Win64; x64) AppleWebKit/537.36"
    }
    url = "https://scrimpr.co.uk/free-money-offers-uk/"
    try:
        r = requests.get(
            url, headers=headers, timeout=15)
        print(f"Scrimpr status: {r.status_code}")
        if r.status_code != 200:
            print(f"Scrimpr blocked: {r.status_code}")
            return []
        soup = BeautifulSoup(r.content, 'html.parser')
        
        # Find offer cards - Scrimpr uses div with class "so-card"
        offer_cards = soup.find_all('div', class_='so-card')
        print(f"Scrimpr cards found: {len(offer_cards)}")
        
        for card in offer_cards[:50]:  # Limit to 50 cards
            # Get offer name from data-name attribute or h3
            offer_name = card.get('data-name', '')
            if not offer_name:
                name_elem = card.find('h3', class_='so-card-platform-name')
                if name_elem:
                    offer_name = name_elem.get_text(strip=True)
            
            # Get reward value from data-value attribute
            reward_value = card.get('data-value', '')
            if not reward_value:
                # Try to extract from reward grid
                reward_elem = card.find(class_=lambda x: x and 'reward' in str(x).lower())
                if reward_elem:
                    reward_text = reward_elem.get_text(strip=True)
                    amounts = re.findall(r'£(\d+(?:\.\d{2})?)', reward_text)
                    if amounts:
                        reward_value = amounts[0]
            
            # Skip if no name or reward
            if not offer_name or not reward_value:
                continue
            
            # Skip "Branded Surveys" offer
            if 'branded surveys' in offer_name.lower():
                continue
            
            # Get category from data-category attribute
            category = card.get('data-category', '').lower()
            if not category:
                category_tag = card.find(class_='so-card-type-tag')
                if category_tag:
                    category = category_tag.get_text(strip=True).lower()
            
            # Get link
            link_elem = card.find('a', href=True)
            link = link_elem['href'] if link_elem else url
            if link.startswith('/'):
                link = 'https://scrimpr.co.uk' + link
            # Scrimpr's own detail pages occasionally 404 while their
            # listing still shows them; their /out/<slug> referral links
            # stay live. Swap known-dead ones for the working referral.
            dead_scrimpr_links = {
                'https://scrimpr.co.uk/offers/budgey/':
                    'https://scrimpr.co.uk/out/budgey',
            }
            if link in dead_scrimpr_links:
                link = dead_scrimpr_links[link]
            
            # Get description from card text
            card_text = card.get_text(separator=' ', strip=True)
            description = card_text[:150] if len(card_text) > 150 else card_text
            
            # Map Scrimpr categories to our categories
            if 'bank' in category or 'switch' in category:
                deal_type = 'bank_switch'
            elif 'invest' in category:
                deal_type = 'invest'
            elif 'cashback' in category:
                deal_type = 'cashback'
            elif 'supermarket' in category or 'food' in category:
                deal_type = 'supermarket'
            elif 'utility' in category or 'energy' in category:
                deal_type = 'utilities'
            elif 'travel' in category:
                deal_type = 'travel'
            elif 'business' in category:
                deal_type = 'business'
            else:
                deal_type = 'other'
            
            # Create deal object
            try:
                reward_float = float(reward_value)
                if reward_float < 5 or reward_float > 1000:
                    continue
            except ValueError:
                continue
            
            deals.append({
                "store": offer_name[:40],
                "item": description[:80],
                "deal_price": f"£{reward_value}",
                "link": link,
                "original_price": "£0",
                "saving_percent": 100,
                "type": "scrimpr",
                "category": deal_type,
                "code": "",
                "steps": [
                    "Read the full offer on Scrimpr",
                    "Follow the referral link",
                    "Complete required steps"
                ],
                "timeFrame": "Check page",
                "source": "Scrimpr",
                "last_updated": datetime.now()
                    .strftime("%Y-%m-%d %H:%M:%S")
            })
        
        # Deduplicate
        seen = set()
        unique = []
        for d in deals:
            key = d["store"].lower()[:10] + d["deal_price"]
            if key not in seen:
                seen.add(key)
                unique.append(d)
        
        print(f"Scrimpr: found {len(unique)} deals")
        return unique
    except Exception as e:
        print(f"Scrimpr failed: {e}")
        return []


# ============================================
# SUPERMARKET DEALS
# ============================================

def get_supermarket_deals() -> List[Dict]:
    """Supermarket deals with stacked prices"""
    return [
        {"store": "Tesco", "item": "Fresh Meat & Fish", "deal_price": "£7.00", "link": "https://www.tesco.com/groceries/en-GB/shop/fresh-food/all", "original_price": "£10.00", "saving_percent": 30, "base_price": 7},
        {"store": "Asda", "item": "Fresh Fruit & Vegetables", "deal_price": "£2.50", "link": "https://groceries.asda.com/deals/fresh-food", "original_price": "£3.50", "saving_percent": 29, "base_price": 2.5},
        {"store": "Sainsbury's", "item": "Meal Deal - Lunch", "deal_price": "£3.50", "link": "https://www.sainsburys.co.uk/meal-deal", "original_price": "£5.00", "saving_percent": 30, "base_price": 3.5},
        {"store": "Iceland", "item": "3 for £10 - Selected Frozen", "deal_price": "£10.00", "link": "https://www.iceland.co.uk/offers", "original_price": "£15.00", "saving_percent": 33, "base_price": 10}
    ]


# ============================================
# CALCULATE STACKED PRICE
# ============================================

def calculate_stacked_price(deal: Dict) -> float:
    """Calculate real price after stacking discounts"""
    store = deal["store"]
    base_price = deal.get("base_price", 0)
    
    if base_price == 0 and "£" in str(deal.get("deal_price", "")):
        match = re.search(r'£(\d+(?:\.\d{2})?)', str(deal["deal_price"]))
        if match:
            base_price = float(match.group(1))
    
    if base_price == 0:
        return 0
    
    stacking_rate = STACKING_RATES.get(store, 4.0)
    savings = base_price * (stacking_rate / 100)
    return round(base_price - savings, 2)


# ============================================
# MAIN SCRAPER FUNCTION
# ============================================

def clean_store_name(store: str) -> str:
    """Clean store names by removing truncation and cleaning up text"""
    # Remove truncation markers (trailing spaces followed by lowercase letter)
    store = re.sub(r'\s+[a-z]$', '', store)
    # Remove trailing punctuation
    store = re.sub(r'[.,;:]$', '', store)
    # Remove common news source suffixes
    suffixes = [' - Daily Express', ' - Metro', ' - which.co.uk', ' - Moneyfacts', 
                ' - Times & Sta', ' - The M', ' - Metro.co.uk']
    for suffix in suffixes:
        if store.endswith(suffix):
            store = store[:-len(suffix)].strip()
    # Capitalize first letter of each word
    keep = {"hsbc": "HSBC", "uk": "UK", "natwest": "NatWest", "tsb": "TSB", "rbs": "RBS", "xtb": "XTB", "aj": "AJ", "etoro": "eToro"}
    return ' '.join(keep.get(word.lower(), word.capitalize()) for word in store.split())


def infer_category(deal: Dict) -> str:
    """Infer category based on store name and item description"""
    store_lower = deal["store"].lower()
    item_lower = deal.get("item", "").lower()
    type_lower = deal.get("type", "").lower()
    
    # Check store names first
    bank_keywords = ["lloyds", "chase", "monzo", "revolut", "first direct", "halifax", 
                     "natwest", "nationwide", "barclays", "santander", "tsb", "co-operative", "bank"]
    investment_keywords = ["freetrade", "robinhood", "plum", "webull", "wealthify", 
                          "moneybox", "ig", "invest", "share", "pension"]
    cashback_keywords = ["topcashback", "quidco", "rakuten", "airtime", "cheddar", 
                        "jam doughnut", "everup", "cashback"]
    supermarket_keywords = ["tesco", "sainsbury", "asda", "iceland", "morrisons", 
                           "waitrose", "aldi", "lidl", "supermarket", "grocer"]
    utility_keywords = ["octopus", "lebara", "energy", "sim", "mobile", "utility"]
    
    combined = store_lower + " " + item_lower + " " + type_lower
    
    if any(keyword in combined for keyword in bank_keywords):
        return "bank_switch"
    elif any(keyword in combined for keyword in investment_keywords):
        return "investment"
    elif any(keyword in combined for keyword in cashback_keywords):
        return "cashback"
    elif any(keyword in combined for keyword in supermarket_keywords):
        return "supermarket"
    elif any(keyword in combined for keyword in utility_keywords):
        return "utilities"
    elif "travel" in combined or "train" in combined:
        return "travel"
    elif "business" in combined:
        return "business"
    elif "free" in combined or "costa" in combined or "waitrose" in combined:
        return "freebies"
    else:
        return "other"


def validate_deal(deal: Dict) -> bool:
    """Validate deal has required fields and reasonable values"""
    required_fields = ["store", "item", "deal_price", "link"]
    for field in required_fields:
        if field not in deal or not deal[field]:
            return False
    
    # Validate deal price format
    deal_price = str(deal["deal_price"])
    if not re.search(r'£?\d+(?:\.\d{2})?', deal_price):
        return False
    
    # Validate link is a URL
    link = str(deal["link"])
    if not link.startswith(("http://", "https://")):
        return False
    
    return True


def carry_forward_source(prev_deals, source_type, new_deals):
    """Keep the previous run's deals for a source whose read failed this run.

    One failed fetch must never wipe a whole source off the live site: if a
    source returns nothing but had deals in the previous run, carry the
    previous deals forward (their original timestamps preserved so staleness
    stays visible) and warn in the run log.
    """
    if new_deals or not prev_deals:
        return new_deals
    carried = [d for d in prev_deals if d.get("type") == source_type]
    if carried:
        print(f"::warning::{source_type}: 0 deals this run, "
              f"carrying forward {len(carried)} from the previous run")
    return carried


def run_all_scrapers() -> Dict:
    """Run all scrapers and save results with enhanced data integrity"""
    print("Money Hunters Scraper Starting...")
    print("=" * 50)
    
    all_deals = []
    
    # Get manual offers (30+)
    print("\n[BOX] Fetching manual offers (bank switches, referrals, cashback)...")
    manual_offers = get_manual_offers()
    all_deals.extend(manual_offers)
    print(f"   Found {len(manual_offers)} manual offers")
    
    # Get supermarket deals
    print("\n[BOX] Fetching supermarket deals...")
    supermarket_deals = get_supermarket_deals()
    all_deals.extend(supermarket_deals)
    print(f"   Found {len(supermarket_deals)} supermarket deals")
    
    # Reddit random posts disabled - too much junk
    # Megalist scraper covers beermoneyuk properly
    reddit_deals = []
    print("📡 Reddit random scraper disabled - using megalist")
    
    # Scrape Google News as MSE replacement
    print("\n📡 Scraping Google News...")
    news_deals = scrape_google_news_deals()
    
    # Scrape HotUKDeals
    # Competitor sites are off unless explicitly enabled: Scrimpr's terms forbid scraping its data for a commercial site,
    # and HotUKDeals currently returns nothing. Replace with official feeds or APIs.
    hotuk_deals = []
    if os.environ.get("ENABLE_HOTUKDEALS") == "1":
        print("\n📡 Scraping HotUKDeals...")
        hotuk_deals = scrape_hotukdeals()
        time.sleep(2)
    
    print("\n📡 Scraping BeermoneyUK Megalist...")
    megalist_deals = scrape_megalist()
    time.sleep(2)

    # Guard against a failed source read wiping a whole source from the site
    prev_deals = []
    try:
        with open("all_deals.json", encoding="utf-8") as f:
            prev_deals = json.load(f).get("deals", [])
    except Exception:
        prev_deals = []
    news_deals = carry_forward_source(prev_deals, "scraped_mse", news_deals)
    megalist_deals = carry_forward_source(prev_deals, "megalist", megalist_deals)
    
    scrimpr_deals = []
    if os.environ.get("ENABLE_SCRIMPR") == "1":
        print("\n📡 Scraping Scrimpr...")
        scrimpr_deals = scrape_scrimpr()
        time.sleep(2)
    
    scraped = reddit_deals + news_deals + hotuk_deals + megalist_deals + scrimpr_deals
    # Clean and validate scraped deals
    cleaned_scraped = []
    for deal in scraped:
        # Clean store name
        if "store" in deal:
            deal["store"] = clean_store_name(deal["store"])
        
        # Add category if missing
        if "category" not in deal:
            deal["category"] = infer_category(deal)
        
        # Validate deal
        if validate_deal(deal):
            cleaned_scraped.append(deal)
        else:
            print(f"   Skipping invalid deal: {deal.get('store', 'Unknown')}")
    
    # Apply filters to scraped deals
    print(f"Scraped total: {len(scraped)}")
    
    # Remove protected stores (Alberto's referral links)
    not_protected = [
        d for d in scraped 
        if not is_protected(d.get('store',''))
    ]
    print(f"After protected filter: {len(not_protected)}")
    
    # Remove non-offers (articles, guides, junk)
    real_offers = [
        d for d in not_protected 
        if is_real_offer(d)
    ]
    print(f"After quality filter: {len(real_offers)}")
    
    # Clean and validate real offers
    cleaned_scraped = []
    for deal in real_offers:
        # Clean store name
        if "store" in deal:
            deal["store"] = clean_store_name(deal["store"])
        
        # Add category if missing
        if "category" not in deal:
            deal["category"] = infer_category(deal)
        
        # Validate deal
        if validate_deal(deal):
            cleaned_scraped.append(deal)
        else:
            print(f"   Skipping invalid deal: {deal.get('store', 'Unknown')}")
    
    # Smart deduplication against manual offers
    manual_store_names = {o["store"].lower() for o in manual_offers}
    unique_scraped = []
    
    for deal in cleaned_scraped:
        deal_store_lower = deal["store"].lower()
        is_duplicate = False
        
        # Check for exact matches or partial matches
        for manual_store in manual_store_names:
            if (deal_store_lower == manual_store or 
                manual_store in deal_store_lower or 
                deal_store_lower in manual_store):
                is_duplicate = True
                break
        
        if not is_duplicate:
            unique_scraped.append(deal)
    
    # Final deduplication by store name
    seen = set()
    final_unique_scraped = []
    for d in unique_scraped:
        key = d.get('store','').lower().strip()[:12]
        if key not in seen:
            seen.add(key)
            final_unique_scraped.append(d)
    
    unique_scraped = final_unique_scraped
    print(f"After dedup: {len(unique_scraped)}")

    # Route scraped deals through the owned referral links where the merchant
    # already has one, so the feed earns like the curated list does.
    unique_scraped = apply_referral_links(unique_scraped, manual_offers)
    
    all_deals.extend(unique_scraped)
    
    # Calculate stacked prices and add missing fields for all deals
    for deal in all_deals:
        # Ensure all deals have category
        if "category" not in deal:
            deal["category"] = infer_category(deal)
        
        # Ensure all deals have type (use category as fallback)
        if "type" not in deal:
            deal["type"] = deal["category"]
        
        # Clean store name if not already cleaned
        if "store" in deal:
            deal["store"] = clean_store_name(deal["store"])
        
        # Calculate stacked prices for supermarkets
        if deal["store"] in STACKING_RATES:
            stacked_price = calculate_stacked_price(deal)
            deal["stacked_price"] = stacked_price
            deal["best_payment_method"] = BEST_PAYMENT.get(deal["store"], "Gift card + loyalty")
            deal["stacking_rate"] = STACKING_RATES.get(deal["store"], 4.0)
        else:
            deal["stacked_price"] = 0
            deal["best_payment_method"] = "N/A"
            deal["stacking_rate"] = 0
        
        deal["last_scraped"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        deal["last_updated"] = deal["last_scraped"]  # kept for older pages; use last_verified for freshness claims
        meta = VERIFIED.get(deal.get("store", "").lower())
        if meta:
            deal["last_verified"] = meta.get("last_verified", "")
            if meta.get("expires"):
                deal["expires"] = meta["expires"]
        elif deal.get("expires") == "2026-12-31":
            deal.pop("expires")  # placeholder date, not a real expiry
    
    # Drop expired deals so stale offers never reach users, whatever the source list says
    today_str = datetime.now().strftime("%Y-%m-%d")
    before_expire = len(all_deals)
    def is_expired(deal):
        v = deal.get("expires") or deal.get("expiry") or deal.get("end_date")
        if not v:
            return False
        try:
            return str(v)[:10] < today_str
        except Exception:
            return False
    all_deals = [d for d in all_deals if not is_expired(d)]
    print(f"Expired deals removed: {before_expire - len(all_deals)}")

    # Sort by stacked price (cheapest first), then by deal amount
    def get_sort_key(deal):
        # Try to extract numeric value from deal_price for sorting
        deal_price = str(deal.get("deal_price", "£0"))
        match = re.search(r'£?(\d+(?:\.\d{2})?)', deal_price)
        amount = float(match.group(1)) if match else 0
        
        stacked = deal.get("stacked_price", 999)
        if stacked > 0:
            return (stacked, -amount)  # Cheapest stacked first, then highest amount
        else:
            return (999, -amount)  # Non-stacked deals after stacked ones
    
    all_deals.sort(key=get_sort_key)
    
    # Save all deals to JSON
    output = {
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_deals": len(all_deals),
        "manual_count": len(manual_offers),
        "supermarket_count": len(supermarket_deals),
        "reddit_count": len(reddit_deals),
        "news_count": len(news_deals),
        "hotukdeals_count": len(hotuk_deals),
        "megalist_count": len(megalist_deals),
        "scrimpr_count": len(scrimpr_deals),
        "unique_scraped_count": len(unique_scraped),
        "sources": ["Manual", "Supermarket", "Reddit r/beermoneyuk", "Google News", "HotUKDeals", "BeermoneyUK Megalist", "Scrimpr"],
        "stacking_rates": STACKING_RATES,
        "deals": all_deals
    }
    
    for label, count in (("Google News", len(news_deals)), ("Megalist", len(megalist_deals))):
        if count == 0:
            print(f"::warning::{label} returned 0 deals this run")
    with open("all_deals.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    # Atom feed for deal readers and aggregators
    try:
        from make_feed import write_feed
        write_feed(output)
        print("\U0001f4e1 feed.xml written")
    except Exception as e:
        print(f"::warning::feed generation failed: {e}")
    
    # Write detailed scrape log
    log = [
        f"Scrape run: {datetime.now()}",
        f"Manual offers: {len(manual_offers)}",
        f"Supermarket deals: {len(supermarket_deals)}",
        f"Reddit deals: {len(reddit_deals)}",
        f"Google News deals: {len(news_deals)}",
        f"HotUKDeals deals: {len(hotuk_deals)}",
        f"Megalist deals: {len(megalist_deals)}",
        f"Scrimpr deals: {len(scrimpr_deals)}",
        f"Cleaned scraped: {len(cleaned_scraped)}",
        f"Unique scraped: {len(unique_scraped)}",
        f"Total written: {len(all_deals)}",
        f"Data quality: {len(cleaned_scraped)}/{len(scraped)} deals passed validation",
    ]
    with open("scrape_log.txt", "w") as f:
        f.write("\n".join(log))
    
    print("-" * 40)
    print(f"✅ Total deals found: {len(all_deals)}")
    print(f"   - Manual offers: {len(manual_offers)}")
    print(f"   - Supermarket deals: {len(supermarket_deals)}")
    print(f"   - Reddit deals: {len(reddit_deals)}")
    print(f"   - Google News deals: {len(news_deals)}")
    print(f"   - HotUKDeals deals: {len(hotuk_deals)}")
    print(f"   - Unique scraped: {len(unique_scraped)}")
    print(f"📊 Data quality: {len(cleaned_scraped)}/{len(scraped)} deals passed validation")
    print(f"💾 Saved to all_deals.json")
    print(f"📝 Log written to scrape_log.txt")
    
    return output


# ============================================
# RUN THE SCRAPER
# ============================================

if __name__ == "__main__":
    run_all_scrapers()
    # Offer auto-update check. Report-only while config/autoupdate.json has auto_apply=false.
    # The scraper is the only writer; a failure here must never break the scrape.
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
        import offer_autoupdate
        offer_autoupdate.run_from_scraper()
    except Exception as e:  # noqa: BLE001
        print(f"auto-update skipped: {e}")
