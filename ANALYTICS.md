# Analytics (Umami Cloud)

Script: `cloud.umami.is/script.js`, website id in each page head. Cookieless; see privacy.html.

## Events
New names (lower case, under 50 characters) are sent **alongside** the older names until about 4 December 2026, then the older ones can be removed.

| New event | Old event | Where | Data |
|---|---|---|---|
| `play-start` | `game_new` / `game_continue` | /play/ when the world loads | `mode` = new or continue |
| `game-complete` | `game_finished` | /play/ end of the build, first time | none |
| `offer-click` | `offer_opened`, `outbound_click` | in-app offer button; links on offers.html and bank-switch.html | `offer` = provider name (app also sends `ad` = yes or no) |
| `newsletter-submit` | none | newsletter-thanks.html (the page Brevo redirects to after sign-up) | none |
| `share-click` | `share_clicked` | game win share, app share buttons | `where` = game, app or offer |

Static links use `data-umami-event` and `data-umami-event-offer` attributes (docs.umami.is/docs/track-events). Game and app events use `umami.track` through `mhTrack`.

## Newsletter event needs one Brevo setting
In Brevo, edit the sign-up form, open the confirmation step and set "redirect to a website page" to `https://moneyhunters.co.uk/newsletter-thanks.html`. Without it `newsletter-submit` never fires.

## UTM
The end-of-game link uses `?utm_source=coinsworth&utm_medium=game&utm_campaign=end_screen`. Umami reads UTM parameters automatically.

## Excluding your own visits
Open `/mh-me.html` once in each browser and press "Do not count my visits", or add `?mh_me=1` to any page address. This sets Umami's documented opt-out flag, `localStorage` key `umami.disabled` = `1` (docs.umami.is/docs/exclude-my-own-visits). `?mh_me=0` turns counting back on. Both pages set the flag before the Umami script loads. `mh-me.html` and `newsletter-thanks.html` are noindex and not in the sitemap.
