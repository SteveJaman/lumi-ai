# Robinhood (read only)

Each person who uses Lumi can connect their own Robinhood account and see it in Lumi. Lumi only
reads. It never places, changes or cancels an order and never moves money; trades happen in Robinhood.

| Piece | Where |
|---|---|
| Sign-in, tokens, read-only MCP client | `modules/robinhood.py` |
| Routes | `/api/robinhood*`, registered from `modules/socketIO.py` |
| Web page | **Robinhood** in the sidebar, `web/robinhood_page.js` |
| Island | a "Robinhood (read only)" notice in the activity feed when the host presses **Refresh** |
| Tokens (gitignored) | `data/credentials/robinhood/user_<id>.json`, one per Lumi user; `clients.json` |

## Connecting

1. Open **Robinhood** and press **Connect Robinhood**.
2. Sign in on robinhood.com in the tab that opens and allow access.
3. Back in Lumi, press **Refresh**.

Connect from the PC that runs Lumi (127.0.0.1), or over https through the tunnel. The sign-in is tied
to the Lumi login that started it, so each user sees only their own account. **Disconnect** deletes
that user's tokens.

How it works: Robinhood's agent server (`https://agent.robinhood.com/mcp/trading`) uses OAuth 2.1 with
PKCE and dynamic client registration. Lumi registers itself once per callback address, sends you to
`robinhood.com/oauth`, trades the code for tokens at `api.robinhood.com`, and refreshes them when they
expire. Sign-in metadata that points anywhere other than those three Robinhood hosts is refused.

## What Lumi reads

After signing in, Lumi lists Robinhood's tools and keeps only the ones that read. A tool must start or
end with list / get / read / search / query / fetch (`mcp_client.is_read_only_tool`) and contain no
trading or money word (order, buy, sell, cancel, transfer, withdraw, deposit, …). The overview calls the
read tools that need no input and whose names mention accounts, portfolio, positions, holdings,
balances or watchlists. **More to look at** lists the rest, for example a quote that takes a symbol.
A call to any other tool is refused in Lumi before anything is sent to Robinhood.

The local model doesn't get these tools: the data is shown on the page, not fed to Lumi's chat.
