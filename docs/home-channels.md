# YouTube and Twitch on Home

**Your feeds** on Home shows who is live and the newest videos from the people you follow, on this PC only. Pick one and it plays on
the page in the site's own player. Lumi can only read your lists: she can't post, subscribe, follow or like.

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
`web/home_shelves.js`. Tokens are in `data/credentials/`, your channels in `data/tasks/home_channels.json`; neither is
committed. The switch for all of it is **YouTube and Twitch** on Connections.
