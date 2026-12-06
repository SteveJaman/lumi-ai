# Lumi 24/7 and on your phone

Lumi keeps running on this PC (her local models need its GPU). Your phone and other devices
reach her over your private Tailscale network. The phone app is Lumi's own web app, installed
to the Home Screen.

## 1. Keep Lumi running: `scripts/lumi_service.py`

A watchdog that starts `main.py --audio local` and starts it again whenever it stops:
- **Restart wait:** 5 s, doubling up to 5 min while Lumi keeps crashing quickly. A run that
  lasts 10 minutes resets it.
- **Log:** Lumi's output goes to `data/tasks/service.log` (rotated at 5 MB).

```powershell
C:/Users/anguy/anaconda3/envs/lumi/python.exe scripts/install_lumi_service.py
```

That registers a Task Scheduler task named **Lumi** for your account. It runs at sign-in,
hidden, and needs no admin rights. `--remove` takes it out again, and `--dry-run` prints the
command. To start it now without signing out: `schtasks /Run /TN Lumi`.

To stop Lumi (she starts again at the next sign-in):

```powershell
C:/Users/anguy/anaconda3/envs/lumi/python.exe scripts/lumi_service.py --stop
```

Windows putting the PC to sleep stops everything. To stay awake while plugged in:
`powercfg /change standby-timeout-ac 0`.

## 2. A private address: `scripts/setup_tailscale.py`

```powershell
C:/Users/anguy/anaconda3/envs/lumi/python.exe scripts/setup_tailscale.py --on
```

This serves Lumi's remote tier (port 5080) at `https://<this-pc>.<tailnet>.ts.net` and adds that
address to `LUMI_PUBLIC_ORIGINS` in `.env`.
- **Who can connect:** only devices signed in to your Tailscale account. Nothing is public, and
  your Lumi login is still required.
- **Before the first `--on`:** turn on **HTTPS Certificates** once in the Tailscale admin
  console (DNS page).
- **Other commands:** with no option it shows the address and what's set up; `--off` stops
  serving it.

**What the phone can do:** the remote tier only answers chat, history, file uploads and voice
messages (`_REMOTE_API_ALLOW` in `modules/socketIO.py`). Dashboard pages, settings, money and
agent controls stay on the PC. Approvals still reach the phone as ntfy pings with Allow/Deny
buttons (`LUMI_PHONE_NOTIFY`).

## 3. The iPhone app

1. Install **Tailscale** from the App Store and sign in with the same account.
2. Open the `https://….ts.net` address in Safari and log in.
3. Tap **Share**, then **Add to Home Screen**.

Lumi then opens full screen with her own icon (`web/manifest.json`, `web/icons/`). Other
computers work the same way: join the tailnet and open the address.
