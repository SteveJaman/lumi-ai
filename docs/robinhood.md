# Robinhood

Each person who uses Lumi can connect their own Robinhood account and see it in Lumi. Lumi and Lux only
read it. You can also place a stock order from the page yourself, once you turn that on (see **Orders**).
Nothing in Lumi moves money in or out of Robinhood.

| Piece | Where |
|---|---|
| Sign-in, tokens, read-only MCP client | `modules/robinhood.py` |
| Routes | `/api/robinhood*`, registered from `modules/socketIO.py` |
| Orders | `modules/robinhood_orders.py`, `web/robinhood_orders.js`, routes `/api/robinhood/orders*` |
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

## Orders

Orders are off until you press **Turn on orders** on the page. Robinhood only accepts them in an Agentic
account, which you open and fund in the Robinhood app.

1. Fill in the ticket: buy or sell, the stock, market or limit, and an amount in dollars or shares.
2. **Preview order** asks Robinhood to simulate it. Nothing is placed. You see the price, the estimated total
   and any warning from Robinhood.
3. **Place order** sends exactly that order. The preview lasts one minute; after that, preview again.

If trade approvals are on in your Robinhood account, Robinhood then asks you to approve it in its app.

| Limit | How it works |
|---|---|
| Who can place one | Only you, with a real click on this PC. No model, tool, schedule, Discord command or voice can, and neither can a phone or a tunnel visitor. |
| Size | At most your limit per order: $50 to start, up to $1000. It counts sells too, and is checked again when you place the order. |
| Kinds | Stocks and ETFs, market or limit, good for the day. No options, crypto, short sales or stop orders. |
| Twice | Each preview has one ID. If Robinhood doesn't answer, **Try again** sends the same ID, so it can't be placed twice. |
| Log | `data/tasks/robinhood_orders/log.jsonl` (stays on this PC). If it can't be written, nothing is sent. |
| Off switch | **Turn off orders** on the page, or `LUMI_ROBINHOOD_ORDERS=0` to remove the ticket. |

**Open orders** lists what is still open in the Agentic account, each with **Cancel order**.

## Help me choose

For someone new to stocks (`modules/stock_guide.py`, `web/stock_guide.js`, routes `/api/robinhood/guide*`).
Say what you want to do, how much money, when you may need it and how a loss would feel, then pick an AI:

| AI | What leaves this PC |
|---|---|
| Lumi's own model | Your answers and holdings stay here. Ticker symbols go to Robinhood and Google News. |
| Claude (your plan) | Also your answers, your holdings here and what was looked up, to Anthropic |
| Codex (your ChatGPT plan) | The same, to OpenAI |

- It reads prices, the past year, earnings dates and headlines, then shows up to three choices and **Wait**.
- The AI has no tools and can't order. Lumi checks each choice: only stocks it looked up, never more than your
  amount or your cash without borrowing, sells only of shares you hold, no leveraged funds, no buys under $5.
- The "at its worst" line and the prices come from Robinhood's data, not from the AI.
- Prices count as fresh for two minutes, then press **Update prices**. Nothing is bought or sold when time runs out.
- **Preview this order** fills the order ticket and previews it. Placing it is still your own click.
- The AI can be wrong and isn't a licensed adviser. Results are kept in memory only. `LUMI_STOCK_GUIDE=0` removes it.

## What Lumi reads

After signing in, Lumi lists Robinhood's tools and keeps only the ones that read. A tool must start or
end with list / get / read / search / query / fetch (`mcp_client.is_read_only_tool`) and contain no
trading or money word (order, buy, sell, cancel, transfer, withdraw, deposit, …). The overview calls the
read tools that need no input and whose names mention accounts, portfolio, positions, holdings,
balances or watchlists. **More to look at** lists the rest, for example a quote that takes a symbol.
A call to any other tool from here is refused in Lumi before anything is sent to Robinhood; the order ticket
uses its own connection, limited to the tools each step needs.

The local model doesn't get these tools: the data is shown on the page, not fed to Lumi's chat.
