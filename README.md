# Never Solve It Twice

**ContextCon: Remember Everything** (YugabyteDB / HackerEarth) — coding
agents theme, with auditability and token-efficiency evidence.

Three coding agents share one governed memory. The **Researcher**
diagnoses a bug once and stores the finding; the **Coder** recalls the
fix instead of re-deriving it; the **Reviewer** answers *"why did the
agent do that?"* from decision traces. The context layer is **Meko**
(Yugabyte's context engine) over a single MCP endpoint.

## Why

Multi-agent coding setups re-pay the same context cost on every agent
and every session: full repo dumps, repeated diagnosis, no audit trail.
Shared, governed memory fixes all three: recall measured on Meko Cloud is 217 tokens (full search payload)
instead of re-reading ~8,000 tokens of context (**97.3% measured
saving**, same answer; local fallback demo: ~43 tokens, 99.5%), private scratch stays private, and every
decision is traceable to the record and agent that produced it.

## Architecture

```
Researcher ─┐
Coder ──────┼─► MekoMCPClient (JSON-RPC 2.0, tools/call) ─► Meko MCP endpoint
Reviewer ───┘            │
                         └─► LocalDatapack fallback (same tool surface)
```

Real Meko MCP tools used: `conversation_create`, `memory_add`,
`memory_search`, `context_search`, `track_token_usage` (local fallback
mirrors them as `memory.put/get/search`, `decision.trace/why`). Records carry
scope (shared/private), author agent, timestamp, content hash and a
monotonic datapack version. See `docs/architecture.md`.

## Run it (zero dependencies, Python 3.10+)

```bash
python3 agents.py          # CLI scenario, prints the audit trail
python3 server.py 8765     # web demo at http://localhost:8765
python3 tests/test_app.py  # test suite
```

## Connect real Meko

```bash
export MEKO_MCP_URL="https://<your-meko-mcp-endpoint>"
export MEKO_API_KEY="<your-key>"   # from the Meko free tier; never commit
python3 server.py
```

Without those variables the app runs on the local datapack fallback and
says so in the UI (`backend: local-fallback`) — demo numbers are never
presented as Meko measurements. If the endpoint is unreachable it falls
back and reports that too.

## Deploy the demo

`static/index.html` is self-contained and deployable to any static host
(GitHub Pages, Netlify, Vercel); without the API server it runs the same
scenario in-browser. With `server.py` it executes the real agent code.

## Measured results

Real run on **Meko Cloud** (2026-12-21, datapack
`contextcon-never-solve-it-twice`, script `real_meko_run.py`):
Researcher `memory_add` stored the diagnosis, Coder `memory_search`
recalled it as top hit, Reviewer `context_search` reconstructed the
decision, `track_token_usage` recorded the measurement in Meko itself.

| Metric | Without shared memory | With recall |
|---|---|---|
| Context tokens per repeated bug | ~8,000 (baseline) | 217 measured search payload |
| Token saving | — | **97.3%** on Meko Cloud |
| Audit answer ("why?") | manual archaeology | memory + decision returned by search |
| Local fallback demo | ~8,000 | ~43 tokens, 99.5% |
| Private-scope leaks in tests | n/a | 0 |

## License

MIT.
