# YouTube and Twitch

**Watch** on Home shows who is live and the newest videos from the people you follow, on this PC only. Pick one and it plays on
the YouTube or Twitch page (also in Apps) in the site's own player. Lumi can only read your lists: she can't post, subscribe, follow or like.

## The two pages

- **YouTube**: Latest, Live, Channels, Playlists and Your lists, plus search (20 searches a day: Google limits them).
- **Twitch**: who's live, categories, channels and search. A channel shows past broadcasts and its most watched clips of
  the last 30 days. Twitch's own chat opens beside the player; signing in to chat happens on Twitch.
- **What plays keeps playing** while you browse. On other pages it shrinks to the corner with a **Stop** button. Only one
  thing plays at a time, in all of Lumi's tabs. On a phone-sized window Twitch stops when you leave its page: its
  player may not be smaller than 400 by 300.
- **⋯ on a video or channel**: play next, save, pin, mute (hidden from your lists, no alerts) or put the channel in a group.
  Pins and groups become filters. They are Lumi's own and change nothing on YouTube or Twitch.
- **Continue watching** is off until you turn it on under Your lists. It holds only what you played in Lumi.
- Some videos can't play outside YouTube. Those open there.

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
