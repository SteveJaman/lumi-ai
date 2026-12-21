# Lumi in your own Firefox

Lumi can use the Firefox you already have open, so you can ask her to browse for you. Clicking and typing still need you to press a button to approve them. This works through a small Firefox add-on in the `extension/firefox` folder, and everything except the short video commands below needs Lumi's agent mode to be on.

## What Lumi can do

- **Search** the web and **open** pages.
- **Read** a page to you: its title, the main text and the links, buttons and boxes you can use.
- **Scroll** up and down, and **go back**.
- **Click and type**, but only after you say yes each time. She tells you what she is about to click or type first.

- **Control the video** on the page, on YouTube and most other sites, without asking each time: play, pause, skip forward or back, jump to a time, volume, mute and full screen. She writes what really happened, not just that she tried.
  Short commands like "pause the video", "skip ahead 30 seconds on YouTube", "go to 20 minutes in the video" or "turn the video volume down to 40" run at once, typed or spoken. They skip the AI model, and she stays quiet unless something failed. Said into the mic with Firefox in front (or within two minutes of a command that worked), the video can be left out: "pause", "go back ten seconds", "go to 7:08", "scroll down", "refresh the page". They only work from this PC, not from Discord or your phone. Settings: [instant-control.md](instant-control.md).
- **Like** a YouTube video, but only after you say yes, because it changes your YouTube account. You need to be signed in to YouTube.

### Let videos start with sound

Firefox stops videos with sound from starting until you click the page yourself, so "play" fails until you allow it. You only do this once per site: open YouTube, click the icon left of the address, and set **Autoplay** to **Allow Audio and Video**.

## What Lumi can never do

- Fill in or read **passwords**, **payment card details** or **ID numbers** (passport, social security, licence, tax, PIN, one-time codes). These show up as "Protected field" and she will not touch them. Type those yourself.
- See your **cookies or saved logins**.
- Read other tabs or sites in the background. She only looks at the page you ask about, when you ask.
- Send what is on a page anywhere on its own.

## Install

You need the `extension/firefox` folder from Lumi.

**To try it (temporary):** open `about:debugging` in Firefox, choose **This Firefox**, then **Load Temporary Add-on**, and pick the `manifest.json` file inside `extension/firefox`. It goes away when Firefox closes.

**To keep it:** Firefox only keeps add-ons that are signed. Sign it as an unlisted add-on at addons.mozilla.org. This step needs your own Mozilla account. Then open the signed `.xpi` file in Firefox to install it.

## Pair it

1. Restart Lumi after updating, open the dashboard's Connections card and click **Browser extension pairing token** to show it.
2. Click the Lumi icon in Firefox and paste the token.
3. Nothing else to turn on: she uses the browser tools when a request needs them.

## Turn it off

Remove the add-on in `about:addons`, or click **Forget token** in the add-on's popup. Either one stops Lumi from reaching your browser at once.

## Known limits

- Some pages (games, maps, heavily animated sites) have buttons Lumi cannot see.
- After a page changes, ask her to read it again; old numbers stop working and she will say so.
- Full screen makes the Firefox window full screen and fills the page with the video. Firefox's tab bar may stay visible, because websites only allow true video full screen on your own click.
- Video controls work on the tab you are looking at, not on videos embedded from another site, and can't skip ads.
- Only about 4,000 characters of a page are read at a time.
- Firefox's own pages (settings, `about:` pages) and the add-on store block add-ons, so she cannot use those.
