# Game portal ports (Coinsworth)

## CrazyGames (NOT ready to submit: blocker below)

**Blocker, found in review 28 Nov 2026:** the Playbook computer, the boss-rematch study
step and every "Read the guide" link are built in JavaScript and open guides on
moneyhunters.co.uk. The build cannot strip those without changing gameplay (a boss rematch
requires reading a guide). Submitting as-is risks rejection under the no off-platform links
rule; the rule text itself is as read by Fo and not independently verified. Decide first:
(a) build a portal variant that shows guide text inside the game and drops the website
gating, or (b) skip CrazyGames. Do not submit this zip until then.

Rules read from docs.crazygames.com on 28 Nov 2026: a "Basic Launch" goes live with
no SDK and no monetization; initial download must be under 50 MB; the CrazyGames SDK
and ad revenue come only with "Full Launch" after their review.

Build: `python3 scripts/build_portal.py` regenerates `portals/build/crazygames/index.html`
and `coinsworth-crazygames.zip` (1.04 MB, `index.html` at the zip root). The build strips
everything that phones home or points off-platform (Umami analytics, the Money Drop
newsletter iframe, canonical and OG/Twitter meta, literal links to moneyhunters.co.uk,
and the share buttons). The build prints a WARNING for anything it cannot remove.

Steps:
1. Sign up free at developer.crazygames.com (email verification) - Albertino's account.
2. "Submit a game" and upload `portals/build/crazygames/coinsworth-crazygames.zip`.
3. Metadata: description and controls drafts below.
4. Covers: 3 images (landscape, portrait, square) plus a preview video; the game name
   goes ON the cover and a raw screenshot is rejected. Ask Fo to generate the covers
   from the game art.
5. After review they select games for Full Launch; the SDK port for ad revenue happens
   then, and Fo builds it.

Flag for the review: the game intro says "Adults only (18+)" (a financial-content
disclaimer). CrazyGames' audience skews young, so expect a question about it. Rewording
to "educational, not financial advice" would widen reach; keeping 18+ is the safer read
of what the game promises.

## GameDistribution (blocked on the account + their docs)
Their docs domain did not resolve and their main site is app-rendered on 28 Nov 2026,
so their exact current requirements are unverified. Known in general: a developer
account at gamedistribution.com, their SDK script plus lifecycle events integrated
before submission, zip upload, review in their dev panel. Once the account exists,
Fo reads the exact spec inside the panel and builds the SDK variant.

## Metadata drafts
Description: "A retro RPG that teaches real UK money skills. Beat money villains by
answering questions on banking, bills, tax and scams. 6 chapters, 368 questions,
autosaves, free."
Controls: "Keyboard arrow keys to move; on-screen touch buttons on mobile; mouse or
tap to answer questions."

## Still Albertino's
The account signups and the actual uploads, unless he tells Fo to create the accounts
under his email and handle the submissions.
