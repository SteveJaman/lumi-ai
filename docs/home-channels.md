# YouTube, Twitch and Holodex

**Paste a link** into the search bar (For you, YouTube, Twitch, Holodex) to a video, stream, VOD or clip and press Enter, then Watch now, Watch later or Play next. A start time in the link (`?t=90`, `1m30s`) is used by Watch now only. A YouTube title and channel come from YouTube's public oEmbed, with no sign-in.

**Watch** on Home shows who is live and the newest videos from the people you follow, on this PC only. Pick one and it plays on
the YouTube, Twitch or Holodex page (also in Apps) in the site's own player. Lumi reads your lists; she can't subscribe or follow. A like, a clip or a Twitch chat message happens only when you press the button, after you allowed it once ([below](#under-the-player)).

![The YouTube page: who is live, topics, and new videos from recommended channels](../site/art/app/youtube-home-1200.webp)

## For you, on Home

Three videos at a time: the newest from your channels, and one from a channel yours recommend that you don't follow (marked
**suggested**). **Refresh** shows three others. What you passed or played stays away until everything has had its turn; that
is remembered in this browser only. Refresh uses no YouTube searches.

## The pages

Four pages with one switch: **For you**, **YouTube**, **Twitch** and **Holodex**. Only For you mixes them. On the others the
sections, the search, who is live and your lists are that platform's, and each page comes back as you left it.

| Page | Sections |
|---|---|
| For you | Live now everywhere, Continue watching, picked videos, live streams in the categories you follow, coming up on Holodex |
| YouTube | Home, Subscriptions, Videos, Live, Playlists, History, Watch later, and search with filters (90 a day: Google limits them) |
| Twitch | Following, Live channels, Browse, Categories, Clips, Past broadcasts, History, Saved |
| Holodex | Live, Upcoming, Agencies, Talents, Clips, Favorites, Saved |

**History**, **Watch later** and **Saved** are Lumi's own lists: YouTube shares neither your history nor your Watch Later list with
other apps, and Twitch has no such lists to read. History is off until you turn it on. Clips and past broadcasts are per category, since Twitch only gives them that way.

## The player

The For you, YouTube, Twitch and Holodex pages scroll as one page: title, sections, player and cards together. When a playing video is
mostly scrolled out of sight it goes on in the corner; scroll up, or press Bigger, and it is back in its place.

There is one player. It keeps playing while you browse, in the corner, with the name of the platform it came from. Changing its size
never reloads it.

| Size | Key | |
|---|---|---|
| Standard | | On its platform's page, with chat, who else is live and what's next beside it. Drag the edge, or use the arrow keys, to resize that side |
| Theater | T | The picture as large as the window allows, the chat beside it, nothing else |
| Mini | I | In the corner, on any page |
| Full screen | F | The whole screen. This one keeps the subtitles; the sites' own full-screen button shows only their player |

Standard and theater are remembered. Escape leaves theater. More keys: **C** subtitles, **H** chat, and for YouTube **K** or play/pause in
the bar, **M** mute, **J** and **L** ten seconds back and forward. They work only while you aren't typing.

What the sites decide: the picture quality is set in their own gear menu; Twitch's play and volume buttons are inside its picture; Twitch's player may not
be smaller than 400 by 300, so on a phone it stops when you leave its page; some videos play only on YouTube and open there.

- **Twitch chat** stands beside the player, drawn by Lumi with your emotes ([below](#under-the-player)); **Twitch's own** is one choice away. **Open chat in Firefox** gives it its own window.
- **Subtitles**: the first button in the bar; the one beside it opens the settings ([how they work](subtitle-architecture.md)).
- **Together**, beside the chat: Lumi, Lux or both watch with you. Off until you turn it on ([details](subtitle-architecture.md#watch-together-moduleswatch_togetherpy)).
- **⋯ on a video or channel**: play next, save, pin, mute (hidden from your lists, no alerts) or put the channel in a group.
  Pins and groups become filters. They are Lumi's own and change nothing on YouTube or Twitch.
- **Up next** plays the next video of the same platform first.
- **Subtitles for any sound**, on For you, is for everything else this PC plays: a video file, another browser.

## Under the player

![A video with comments beside it and Like, Dislike and Speed below](../site/art/app/youtube-video-1200.webp)

- **Watching now, the running time, views, likes**: from the site's own data, once a minute while you look (needs your sign-in).
- **Like and Dislike** (YouTube): the first press explains and offers **Continue at Google**. Google describes that permission as managing your
  YouTube account; Lumi uses it only to set your like or dislike when you click, and to read comments.
- **Dislike count**: YouTube shows it only to a video's owner. The number here is the estimate of
  [Return YouTube Dislike](https://returnyoutubedislike.com), the service behind the browser extension. It is sent the video's id, nothing about you
  and none of your votes. `LUMI_YT_DISLIKES=0` turns it off.
- **Chat and comments** (YouTube): a live stream has YouTube's own chat beside it, opened on **Live chat** (every message; the chat's own menu has Top
  chat). A past stream that kept its chat also has a **Replay** tab, its chat replay following the video, next to its comments. For both, Lumi reads the video's public page
  once to ask the frame for them; YouTube's replay frame has stayed empty in testing, so **Chat replay in Firefox** opens the video there too. A Twitch
  past broadcast's chat replay is only on Twitch's own page, and the same button opens it.
  A finished video has its comments, Top or Newest. Comments need the same
  permission, or your own `YOUTUBE_API_KEY`.
- **Moving through a video**: the line above the buttons, also back through a live stream as far as YouTube keeps it; **Live** goes back to now.
  Twitch doesn't let another page move a live stream; past broadcasts have Twitch's own bar in the picture.
- **Clip** (Twitch): the last 90 seconds, as a clip on your account; its page opens in Firefox, where you trim and publish it. YouTube makes clips
  only on its own page, so there the button opens the video at that moment.
- **Twitch chat** with 7TV, BetterTTV and FrankerFaceZ emotes: the 7TV extension doesn't work in an embedded chat, so Lumi draws it
  (`web/twitch_chat.js`): read without an account from Twitch's chat server, emotes from the three services. Tab finishes an emote's name, **Emotes** lists them.
  Writing needs **Continue at Twitch** once (`user:write:chat`, `clips:edit`). **Twitch's own** in the same menu shows the site's chat instead.

![A Twitch stream with the chat beside it and the emote list open](../site/art/app/twitch-emotes-1200.webp)

The pictures use sample channels, comments and chat.

### Your browser extensions

Lumi's pages run in the browser you open them with, so its extensions are already there; nothing has to be installed in Lumi. Whether one works on a
video or chat inside the page is the extension's own choice (checked in their manifests, December 2026, Firefox): SponsorBlock, uBlock Origin,
Privacy Badger, Control Panel for YouTube and Better Volume Booster include YouTube's embedded player; BetterTTV and LiveTL include Twitch's own
embedded chat (choose **Twitch's own**); 7TV, Return YouTube Dislike and TTV LOL PRO don't list the embedded pages. Lumi's own browser (the Browser page)
is a separate Chromium that can't run Firefox extensions.

Nothing of a chat, a comment or a title reaches Lumi's chat, tools or memory, and none of it is saved.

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

**Channels** also takes a channel link or name. Those come from public pages. They have no alerts. With **Holodex**
picked on Home, **Channels** opens the Holodex page's **Favorites**, where its channels are set up.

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
