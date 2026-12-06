# Trade signal scanner (preview only)

`modules/trading_scanner.py` reads market data through the read-only Robinhood connection
(`modules/robinhood.py`, see `docs/robinhood.md`), checks a fixed set of rules, and writes a JSON log.
Every match is recorded as `"PREVIEWED"` with `order_id: null`. Lumi never places, changes or cancels
an order: the module has no order code, and the Robinhood session it uses lists and calls only read tools.

## Engine

- **Data** (one Robinhood session): `get_accounts` (picks the account with `agentic_allowed`),
  `get_portfolio`, `get_equity_positions`, `get_equity_orders` (open), `get_equity_quotes`, and
  `get_equity_historicals` at `5minute` (last 6 days) and `day` (last 120 days). Robinhood has no
  15-minute interval, so `to_15m()` combines three 5-minute bars.
- **Indicators**: EMA20 (SMA-seeded) and Wilder RSI14 on 15-minute and daily closes; VWAP of the
  latest session's 15-minute bars on the typical price.
- **Entry (BUY)**: last ≤ EMA20(15m) or VWAP, and RSI14(15m) ≤ 45. Limit = min(bid, EMA20).
  Size = $25 default, never above $50, and never into the $5 cash reserve. Brackets +4% / −2%.
- **Exit (SELL)** for agentic positions: gain ≥ +3.5% (take profit) or ≤ −2% (cut loss); limit = bid.
- **Guards**: halt when there's no agentic account or buying power < $10; skip a ticker with an
  open order; at most 3 positions.
- `evaluate()` is a pure function of the snapshot and the rules (tests feed it fixed data).

Overrides go in `data/tasks/signals/rules.json` (keys of `DEFAULT_RULES`); `max_notional` is held at
$50 whatever the file says. The last log per user is `data/tasks/signals/last_<user>.json`.

## Execution adapters

Matched rows go through an `ExecutionAdapter` (`handle(row, log) -> {"status", "order_id"}`).
Lumi ships one, `PreviewAdapter` (mode `PREVIEW_ONLY`), and its own callers always use it:
the `run_trade_scanner` tool, the web page and the scheduler. A different adapter can be passed to
`scan(..., adapter=...)` from your own Python code only; it is not reachable from tool arguments,
chat or the web API.

## Where it shows up

- **Tool** `run_trade_scanner(tickers?, action_filter: all|buy|sell, max_notional_usd ≤ 50,
  execution_mode: "PREVIEW_ONLY")`, offered to the local model once a Robinhood account is connected.
  Any other `execution_mode` is refused.
- **Web**: Robinhood page → "Signals (preview only)" card with Scan now, the rows (hover for the
  reason) and the JSON log. `GET/POST /api/robinhood/signals` (logged in; CSRF on POST).
- **Schedule**: weekdays at 10:00 and 15:30 US/Eastern for each connected user.
- **Island**: one "Signals (preview only)" notice per scheduled or host scan.
