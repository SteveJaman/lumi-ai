# YouTube, Twitch and Holodex

**Watch** on Home shows who is live and the newest videos from the people you follow, on this PC only. Pick one and it plays on
the YouTube, Twitch or Holodex page (also in Apps) in the site's own player. Lumi can only read your lists: she can't post, subscribe, follow or like.

## For you, on Home

Three videos at a time: the newest from your channels, and one from a channel yours recommend that you don't follow (marked
**suggested**). **Refresh** shows three others. What you passed or played stays away until everything has had its turn; that
is remembered in this browser only. Refresh uses no YouTube searches.

## The pages

- **Live now**, on Home and on top of every page, is one row of everyone you follow who is live on YouTube, Twitch and
  Holodex: pinned channels first, then by viewers. Scroll it sideways or use its arrows. A stream that is on both YouTube
  and Holodex shows once. On a page's Live tab the row holds the other sites (**Also live**).
- **YouTube**: Discover, Latest, Live, Channels, Playlists and Your lists, plus search with filters (90 a day: Google limits them).
- **Twitch**: Discover, who's live, categories, channels and search. A channel shows past broadcasts and its most watched clips of
  the last 30 days. Twitch's own chat opens beside the player; signing in to chat happens on Twitch.
- **What plays keeps playing** while you browse. On other pages it shrinks to the corner with a **Stop** button. Only one
  thing plays at a time, in all of Lumi's tabs. On a phone-sized window Twitch stops when you leave its page: its
  player may not be smaller than 400 by 300.
- **Subtitles** under whatever plays turns live English subtitles on or off, for Japanese or English speech. With a livestream
  Lumi remembers it: on, and the next livestream starts with them. **Watch with subtitles** on a live stream does both at once,
  **Japanese text** shows or hides the original, **Large** fills the window (Escape goes back). They sit under the picture, so
  YouTube's or Twitch's own full screen hides them: use Large. They run on this PC (`docs/activity-feed.md`).
- **⋯ on a video or channel**: play next, save, pin, mute (hidden from your lists, no alerts) or put the channel in a group.
  Pins and groups become filters. They are Lumi's own and change nothing on YouTube or Twitch.
- **Continue watching** is off until you turn it on under Your lists. It holds only what you played in Lumi.
- Some videos can't play outside YouTube. Those open there.
- **Holodex**: your favorites live and coming up, whole groups such as Hololive, a filter, **Subtitles for any sound** on this PC, and
  under **Channels and groups** what you add or remove (it was a card at the bottom of Home). The key: `docs/activity-feed.md`.

## YouTube

1. On Home, press **Sign in to YouTube** and choose the Google account you watch with. Google's own page asks; Lumi
   never sees your password.
2. It uses the Google client file you added for Calendar and Gmail (Connections). In that Google Cloud project, turn
   on **YouTube Data API v3** (APIs & Services, Library). While the project is in testing, the account must be one of
   its test users, and Google ends the sign-in after 7 days.

This sign-in is separate from the Calendar and Gmail one. Signing out here deletes it from this PC. Google cancels
everything an app was given at once, so Lumi only cancels it at Google when Calendar and Gmail aren't connected.

New videos are looked up every 15 minutes, less often with more than about 70 subscriptions (200: about every 40
minutes), to stay inside Google's free daily limit. Shorts and streams that haven't started are left out.

## Twitch

1. Register an application at <https://dev.twitch.tv/console/apps>: any name, redirect URL `http://localhost`,
   category Other, Client Type **Public**. Twitch wants two-factor sign-in on your account first.
2. On Home, press **Sign in to Twitch**, paste the Client ID (no secret), then enter the code Lumi shows on twitch.tv.

`TWITCH_CLIENT_ID` in `.env` works too.

## Alerts

Lumi tells you when someone you follow goes live, on the dashboard and the Island (the switch is under **Channels**).
Whoever was already live when she started isn't announced. Neither site lets an app read your notification bell, so
these are Lumi's own alerts.

## Without signing in

**Channels** also takes a channel link or name. Those come from public pages. They have no alerts.

Code: `modules/follows.py` (accounts and alerts), `modules/home_channels.py` (channels you add, `/api/home/channels`),
`modules/watch.py` (browsing and your lists, `/api/watch`), `web/home_shelves.js`, `web/watch_browse.js`,
`web/media_player.js`. Tokens are in `data/credentials/`, your channels in `data/tasks/home_channels.json`, your lists in
`data/tasks/watch.json`; none are committed. The switch for all of it is **YouTube and Twitch** on Connections.

## Your own Firefox

Signing in, and every "Open on YouTube" or "Open on Twitch" button, opens a tab in the Firefox you use every day, so
your own accounts are there. Lumi only hands Firefox an address; she reads no cookies or passwords. Google sends the
YouTube sign-in back to Lumi, so be signed in to Lumi in Firefox too (or sign in there and reload that page).
The player and chat inside Lumi use the accounts of the browser that shows Lumi: open Lumi in Firefox to have yours.
`LUMI_LINKS_FIREFOX=0` goes back to the browser that shows Lumi.

## Discover

The sites don't share their own recommendations, and youtube.com and twitch.tv refuse to open inside another page, so
Lumi makes her own from what their APIs offer:

- **YouTube, For you:** channels that the ones you follow feature on their page and you don't follow, with the newest
  video of each from the last 90 days. She asks about up to 60 of your channels, others each day, twice a day at most.
- **Topics:** YouTube's popular chart for your country and that section. A section without a chart, and topics you add,
  use a search. Google allows 100 searches a day; Lumi stops at 90.
- **Twitch, For you:** the six categories you pinned or your channels stream most, without the channels you follow.
- **Muted** channels stay out of Discover too. Shorts are left out.
- Language, country and the last tab are kept in this browser. Topics and pinned categories are kept in `data/tasks/watch.json`.
