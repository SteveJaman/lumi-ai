# Tests

Two kinds of test live here:

1. **Pytest suite** — small, targeted unit tests. Run under `pytest`.
2. **Standalone harnesses** — larger diagnostic scripts you run
   directly with `python`. They print their own pass/fail summary and
   exit non-zero on failure, but they are not pytest-collected.

The pytest suite needs no external services. The harnesses skip or
bypass services that are not running; `test_comprehensive.py` and
`test_vtube_motion.py` need the real hardware or app for full coverage.

## What's covered

### Pytest suite

| File | What it tests |
|---|---|
| `test_sdk_protocol.py` | Wire format builders, `ActionSpec` roundtrip |
| `test_llm_providers.py` | `parse_model_spec`, `make_model_spec`, `mask_key` |
| `test_agent_tools.py` | `_safe_path` sandbox — refuses escapes from `WORKSPACE_ROOT` |
| `test_streaming.py` | Dormant streaming code (flag forced on): subtitle chunking and timing, OBS failure handling, `LUMI_PUBLIC_ORIGINS` parsing, `/api/stream/*` routes, `setup_tunnel.py` `.env` writer |
| `test_remote_tiers.py` | Remote (tunnel-port) requests get 403 on every host-only route (including the Games page routes) and on chat commands; local requests get 200; headers can't upgrade a remote request; the Minecraft AI switch and the directive box validate input, check CSRF, and report a stopped bot as 503; the HUD's drop action is whitelisted, texture names can't escape their folder, skin uploads need CSRF and a PNG; and the server switch reports an unreachable world with its reason |
| `test_registration_block.py` | Registration refused on the tunnel port even with `Origin: http://127.0.0.1:5000`, refused with Cloudflare headers, refused for non-loopback peers; `cf-` usernames reserved |
| `test_remote_auth_flow.py` | Browser path through the tunnel port: `/` → `/login`, static assets, login cookie flags (`Secure; HttpOnly; SameSite=Lax; Path=/`), authenticated `/api/status`, a real socket.io connection, bad-origin handshake refused |
| `test_log_events_proxy.py` | `/api/log_events` mirrors `log_hub.get_events()`, needs auth, refused for remote sessions |
| `test_cf_access.py` | Cloudflare Access JWT verification (signature, issuer, audience, expiry), sign-in only with `TRUST_CLOUDFLARE_ACCESS`, email header alone ignored |
| `test_healthz.py` | `/healthz` answers without auth on both ports |
| `test_tunnel_port_origin.py` | A browser opened directly at the tunnel port (`Origin: http://127.0.0.1:5080`) can sign in and connect socket.io, and still gets the remote tier; other loopback ports stay refused |
| `test_tunnel_manager.py` | `modules/tunnel.py` with `cloudflared` faked: URL from log output and from the `/quicktunnel` metrics endpoint, missing binary, early exit, timeout cleanup, terminate→kill, port-5000 refusal, `.env` origin bookkeeping |
| `test_desk_sync.py` | Claude and Codex conversations: one writer each, watch-only projects, nothing private kept |
| `test_home_channels.py`, `test_follows.py`, `test_watch.py`, `test_firefox_links.py` | YouTube and Twitch: read-only sign-ins, tokens never reach the page, limits, fixed addresses only |
| `test_seasonal.py`, `test_web_chase.py` | Holiday looks and the wake-up screen; also run `node tests/seasonal.test.mjs` and `node tests/chase.test.mjs` |
| `test_main_banner.py` | `main.start_tunnel()` / `print_banner()`: public URL shown, "not started" on failure, off by default, no tunnel without Lumi's remote-tier listener |

`conftest.py` provides `live_lumi`, which runs the real
`SocketIOServer.start_sites()` on two free loopback ports (main and tunnel)
against a temp user DB and `.env`.

### Standalone harnesses

| File | What it tests |
|---|---|
| `test_debug.py` | Whole-project health check: workspace layout, Python syntax, imports, constants, persona YAML, signals, agent tool schemas, Ollama connectivity, storage writability, ports, config files, module shape, smoke tests, optional deps |
| `test_all_features.py` | **End-to-end feature smoke test.** Walks every major subsystem — environment, core + optional deps, module imports, constants, ChromaDB round-trip, Ollama connectivity, agent tool schema, path sandbox, shell guards, provenance wrapping, secret redaction, web assets, SDK files/token/allowlist, ffmpeg, VTube Studio, Discord token, prompter surface. Prints a color-coded PASS/FAIL/SKIP summary. Optional subsystems (Discord, VTS, cloud providers) report SKIP rather than FAIL when unconfigured — set `LUMI_STRICT=1` to force them into failures. |
| `test_comprehensive.py` | Integration and hardware checks: audio output routing, database locks and integrity, library indexer and ChromaDB collection, prompt assembly and persona resolution, agent tool dispatch mapping |
| `test_performance.py` | Benchmarks critical path latency, memory retrieval scaling, and serialization efficiency across core modules |
| `test_vtube_motion.py` | Interactive VTube Studio motion check. Opens its own pyvts connection (separate plugin name and token) and drives each motion channel through a scripted sequence so you can confirm range by eye. Needs VTS running |

There is no dedicated Phase 9 security harness in the repo. The guards
that `test_all_features.py` covers (path sandbox, shell guards,
provenance wrapping, secret redaction) are the automated check; the
rest are verified by reading the code paths listed in
[`../docs/security.md`](../docs/security.md). The earlier edge-hardware
harness (`test_edge.py`) was removed with the edge layer in commit
`babb3fa`.

## Run

### Pytest suite

```powershell
pytest tests/
pytest tests/test_agent_tools.py -v
```

### Standalone harnesses

```powershell
python tests/test_all_features.py
python tests/test_debug.py
python tests/test_comprehensive.py
python tests/test_performance.py
python tests/test_vtube_motion.py   # VTS must be running
```

### Strict mode

`test_all_features.py` treats unconfigured optional subsystems
(Discord, VTube Studio, cloud LLM providers, Ollama) as **SKIP**, not
**FAIL**, so the suite runs clean on a fresh checkout with no external
services. When you want a hard gate — e.g. in CI or before a release —
set:

```powershell
$env:LUMI_STRICT="1"
python tests/test_all_features.py
```

Under strict mode, any SKIP becomes a non-zero exit. Use this only on
a machine where Discord, VTS, and Ollama are actually running.

### What "SKIP" means

A SKIP from `test_all_features.py` always carries a reason in the
output, e.g. `(Ollama not reachable at http://127.0.0.1:11434)` or
`(needed for Discord integration)`. If a check you *know* should pass
is skipping, the harness's function-name lookup for that check didn't
match your code — check the reason text and grep the harness for the
name it tried, then update the harness or the module.

## Interpreting failures

All standalone harnesses exit `0` on success and `1` on failure, so
they compose cleanly with shell chaining:

```powershell
python tests/test_all_features.py; if ($LASTEXITCODE -eq 0) { python tests/test_debug.py }
```

`test_all_features.py` prints a final block listing every failure by
name with its exception detail, so you can jump straight to the
offending subsystem without scrolling the per-section output.