"""Meko context-layer client (MCP-style) with a local fallback.

ContextCon requires Meko (Yugabyte's context engine) as the context layer,
reached through a single MCP endpoint. This module defines the exact tool
surface the app uses, so swapping the local fallback for the real Meko
endpoint is a configuration change, not a rewrite:

    MEKO_MCP_URL=https://<meko-mcp-endpoint>   # from the Meko free tier
    MEKO_API_KEY=<key>                          # never commit this

Without those variables the app runs on LocalDatapack, a governed
shared/private memory with decision traces and content-hash versioning
that mirrors the Meko datapack operations used here. Every call is
recorded as a trace so "why did the agent do that?" is answerable.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from dataclasses import dataclass, field

# MCP tool names used by this app (single endpoint, JSON-RPC 2.0).
TOOLS = {
    "put": "memory.put",          # store a record (shared or private scope)
    "get": "memory.get",          # exact recall by key
    "search": "memory.search",    # relevance-scored retrieval
    "trace": "decision.trace",    # append a decision trace entry
    "why": "decision.why",        # explain a key/decision from traces
    "version": "datapack.version" # current datapack version stamp
}


def _hash(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, default=str).encode()
    ).hexdigest()[:12]


@dataclass
class LocalDatapack:
    """Governed in-memory datapack: shared + per-agent private scopes,
    decision traces, hash versioning. Mirrors the Meko operations above."""

    store: dict = field(default_factory=dict)
    traces: list = field(default_factory=list)
    version_counter: int = 0

    def put(self, agent: str, key: str, value, scope: str = "shared") -> dict:
        owner = "shared" if scope == "shared" else agent
        self.version_counter += 1
        rec = {
            "agent": agent, "key": key, "value": value, "scope": scope,
            "owner": owner, "ts": time.time(), "hash": _hash(value),
            "version": self.version_counter,
        }
        self.store[(owner, key)] = rec
        self.traces.append({"op": "put", **rec})
        return rec

    def get(self, agent: str, key: str, scope: str = "shared"):
        owner = "shared" if scope == "shared" else agent
        rec = self.store.get((owner, key))
        self.traces.append(
            {"op": "get", "agent": agent, "key": key, "scope": scope,
             "hit": rec is not None, "ts": time.time()}
        )
        return rec

    def search(self, agent: str, query: str, limit: int = 5) -> list:
        """Keyword relevance over shared records visible to the agent."""
        terms = {t.lower() for t in query.split() if len(t) > 2}
        scored = []
        for (owner, key), rec in self.store.items():
            if owner not in ("shared", agent):
                continue
            text = (key + " " + json.dumps(rec["value"], default=str)).lower()
            score = sum(1 for t in terms if t in text)
            if score:
                scored.append((score, rec))
        scored.sort(key=lambda s: -s[0])
        hits = [r for _, r in scored[:limit]]
        self.traces.append(
            {"op": "search", "agent": agent, "query": query,
             "hits": [r["key"] for r in hits], "ts": time.time()}
        )
        return hits

    def trace(self, agent: str, decision: str, rationale: str, key: str = "") -> dict:
        entry = {"op": "decision", "agent": agent, "decision": decision,
                 "rationale": rationale, "key": key, "ts": time.time()}
        self.traces.append(entry)
        return entry

    def why(self, key: str) -> list:
        return [t for t in self.traces if t.get("key") == key]

    def version(self) -> dict:
        return {"version": self.version_counter, "records": len(self.store),
                "traces": len(self.traces)}


class MekoMCPClient:
    """JSON-RPC 2.0 client for the real Meko MCP endpoint.

    Activated only when MEKO_MCP_URL is set. Falls back to LocalDatapack
    on any transport error so the demo never hard-fails; the fallback is
    reported in `backend` so results are never misrepresented.
    """

    def __init__(self, url: str | None = None, api_key: str | None = None):
        self.url = url or os.environ.get("MEKO_MCP_URL", "")
        self.api_key = api_key or os.environ.get("MEKO_API_KEY", "")
        self.local = LocalDatapack()
        self.backend = "meko-mcp" if self.url else "local-fallback"
        self._id = 0

    def _call(self, tool: str, params: dict):
        if not self.url:
            raise ConnectionError("MEKO_MCP_URL not set")
        self._id += 1
        body = json.dumps({
            "jsonrpc": "2.0", "id": self._id, "method": "tools/call",
            "params": {"name": TOOLS[tool], "arguments": params},
        }).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read())
        if "error" in payload:
            raise RuntimeError(str(payload["error"]))
        return payload.get("result")

    def _dispatch(self, tool: str, params: dict, local_fn):
        if self.url:
            try:
                return self._call(tool, params)
            except Exception:
                self.backend = "local-fallback (meko unreachable)"
        return local_fn()

    def put(self, agent, key, value, scope="shared"):
        return self._dispatch("put", {"agent": agent, "key": key,
                               "value": value, "scope": scope},
                              lambda: self.local.put(agent, key, value, scope))

    def get(self, agent, key, scope="shared"):
        return self._dispatch("get", {"agent": agent, "key": key, "scope": scope},
                              lambda: self.local.get(agent, key, scope))

    def search(self, agent, query, limit=5):
        return self._dispatch("search", {"agent": agent, "query": query,
                                  "limit": limit},
                              lambda: self.local.search(agent, query, limit))

    def trace(self, agent, decision, rationale, key=""):
        return self._dispatch("trace", {"agent": agent, "decision": decision,
                                 "rationale": rationale, "key": key},
                              lambda: self.local.trace(agent, decision, rationale, key))

    def why(self, key):
        return self._dispatch("why", {"key": key}, lambda: self.local.why(key))

    def version(self):
        return self._dispatch("version", {}, lambda: self.local.version())
