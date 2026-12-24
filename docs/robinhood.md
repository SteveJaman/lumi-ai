# Robinhood

Each person who uses Lumi can connect their own Robinhood account and see it in Lumi, read only. Lumi has no
code that can place an order or move money. (v1.8 had an order ticket on the page; v1.9 removed it.)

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

## Help me choose

For someone new to stocks (`modules/stock_guide.py`, `web/stock_guide.js`, routes `/api/robinhood/guide*`).
Say what you want to do, how much money, when you may need it and how a loss would feel, then pick an AI:

| AI | What leaves this PC |
|---|---|
| Lumi's own model | Your answers and holdings stay here. Ticker symbols go to Robinhood and Google News. |
| Claude (your plan) | Also your answers, your holdings here and what was looked up, to Anthropic |
| Codex (your ChatGPT plan) | The same, to OpenAI |

- It reads prices, the past year, earnings dates and headlines, then shows up to three choices and **Wait**.
- The AI has no tools. To act on a choice, use Robinhood's own app. Lumi checks each choice: only stocks it looked up, never more than your
  amount or your cash without borrowing, sells only of shares you hold, no leveraged funds, no buys under $5.
- The "at its worst" line and the prices come from Robinhood's data, not from the AI.
- Prices count as fresh for two minutes, then press **Update prices**. Nothing is bought or sold when time runs out.
- The AI can be wrong and isn't a licensed adviser. Results are kept in memory only. `LUMI_STOCK_GUIDE=0` removes it.

## What Lumi reads

After signing in, Lumi lists Robinhood's tools and keeps only the ones that read. A tool must start or
end with list / get / read / search / query / fetch (`mcp_client.is_read_only_tool`) and contain no
trading or money word (order, buy, sell, cancel, transfer, withdraw, deposit, …). The overview calls the
read tools that need no input and whose names mention accounts, portfolio, positions, holdings,
balances or watchlists. **More to look at** lists the rest, for example a quote that takes a symbol.
A call to any other tool is refused in Lumi before anything is sent to Robinhood.

The local model doesn't get these tools: the data is shown on the page, not fed to Lumi's chat.
