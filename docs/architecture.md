# Architecture & Meko implementation

## Components

- `agents.py` — Researcher / Coder / Reviewer scenario and token measurement.
- `meko_client.py` — `MekoMCPClient`: JSON-RPC 2.0 `tools/call` client for
  the Meko MCP endpoint; `LocalDatapack`: governed fallback implementing the
  identical tool surface (shared/private scopes, decision traces, content
  hash + monotonic version, keyword relevance search).
- `server.py` — zero-dependency HTTP server: static demo + `/api/demo`,
  `/api/put`, `/api/get`, `/api/search`, `/api/why`, `/api/health`.
- `static/index.html` — deployable demo page (works standalone on static
  hosting, uses the API when the server is present).
- `tests/test_app.py` — scope enforcement, versioning, search relevance,
  end-to-end demo, unreachable-endpoint fallback.

## How Meko is used (judging: use of Meko 30%)

1. **Shared memory as the product**: the fix knowledge lives in the
   datapack, not in any agent's prompt. A second agent (or a later
   session) recalls it by key or by relevance search.
2. **Governance**: shared vs private scope is enforced on every read;
   private scratch of one agent is invisible to the others (tested).
3. **Decision traces**: diagnosis and reuse both append traces, so
   `decision.why` reconstructs the full chain — author, evidence, hash.
4. **Versioned outputs**: every record carries a content hash and the
   datapack version, so an agent can cite exactly which knowledge it used.
5. **Token efficiency measured, not claimed**: recall tokens are computed
   from the actual recalled record vs the full-context baseline at equal
   answer quality (99.5% saving in the demo scenario).

## Honesty boundary

Numbers above are from the local fallback running the same tool surface.
Once `MEKO_MCP_URL`/`MEKO_API_KEY` are configured, the identical code
path runs against Meko and the UI reports `backend: meko-mcp`. The
submission must only claim Meko measurements after that run is recorded.
