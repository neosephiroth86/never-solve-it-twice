#!/usr/bin/env python3
"""Real Meko Cloud run: Researcher/Coder/Reviewer on the project datapack.

Uses the Muse custom.meko connector client (credential stays in the
Secure Vault, passed as a surrogate; never printed). Measures recall
tokens from the actual Meko search result vs the synthetic full-context
baseline used in the local demo (8,000 tokens).
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CLIENT = Path.home() / "workspace/custom-connectors/custom.meko/bin/client.py"
DATAPACK_ID = "2544e39c-7dc4-4417-8a76-985365659c1c"  # contextcon-never-solve-it-twice
FULL_CONTEXT_TOKENS = 8000


def call(tool, args):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(args, f)
        path = f.name
    t0 = time.time()
    out = subprocess.run(
        [sys.executable, str(CLIENT), "call-tool", "--name", tool,
         "--arguments-file", path],
        capture_output=True, text=True, timeout=120)
    dt = round(time.time() - t0, 2)
    if out.returncode != 0:
        raise RuntimeError(f"{tool} failed: {out.stderr.strip()[:300]}")
    result = json.loads(out.stdout)
    text = "".join(c.get("text", "") for c in result.get("content", []))
    try:
        return json.loads(text), dt
    except json.JSONDecodeError:
        return {"raw": text}, dt


def tokens(obj):
    return max(1, len(json.dumps(obj, default=str)) // 4)


def main():
    events = []
    # Researcher conversation + finding + decision trace
    conv, dt = call("conversation_create", {
        "datapack_id": DATAPACK_ID, "agent_id": "researcher",
        "title": "Never Solve It Twice - Researcher diagnosis"})
    conv_id = conv["id"]
    events.append(f"researcher conversation_create {dt}s id={conv_id}")
    finding = ("bug:login-timeout | cause: auth token expires after 30s, "
               "refresh scheduled at 45s | fix: refresh token at 20s, "
               "retry once on 401 | evidence: logs show 401 spike 30s "
               "after login, 3/3 repro | decision: root-cause = token "
               "expiry, because the 401 spike lands exactly at 30s in "
               "3/3 repros")
    mem, dt = call("memory_add", {
        "datapack_id": DATAPACK_ID, "conversation_id": conv_id,
        "agent_id": "researcher", "text": finding,
        "metadata": json.dumps({"key": "bug:login-timeout", "scope": "shared",
                     "project": "never-solve-it-twice"})})
    events.append(f"researcher memory_add {dt}s -> {json.dumps(mem)[:200]}")

    # Coder: recall via search instead of re-diagnosing
    conv2, dt = call("conversation_create", {
        "datapack_id": DATAPACK_ID, "agent_id": "coder",
        "title": "Never Solve It Twice - Coder recall"})
    conv2_id = conv2["id"]
    hits, dt = call("memory_search", {
        "datapack_id": DATAPACK_ID, "conversation_id": conv2_id,
        "agent_id": "coder", "query": "login token expiry 401 refresh fix",
        "limit": 3})
    events.append(f"coder memory_search {dt}s -> {json.dumps(hits)[:400]}")
    recall_tokens = tokens(hits)
    saving = round(100.0 * (1 - recall_tokens / FULL_CONTEXT_TOKENS), 1)

    # Reviewer: audit via context search
    conv3, dt = call("conversation_create", {
        "datapack_id": DATAPACK_ID, "agent_id": "reviewer",
        "title": "Never Solve It Twice - Reviewer audit"})
    audit, dt = call("context_search", {
        "datapack_id": DATAPACK_ID, "conversation_id": conv3["id"],
        "agent_id": "reviewer",
        "query": "why was the login-timeout fix refresh at 20s chosen?",
        "limit": 3})
    events.append(f"reviewer context_search {dt}s -> {json.dumps(audit)[:400]}")

    # Track measured token usage in Meko itself
    usage, dt = call("track_token_usage", {
        "datapack_id": DATAPACK_ID, "conversation_id": conv2_id,
        "name": "coder-recall-vs-full-context",
        "input_tokens": recall_tokens, "total_tokens": recall_tokens})
    events.append(f"track_token_usage {dt}s -> {json.dumps(usage)[:200]}")

    print("\n".join(events))
    print(json.dumps({
        "backend": "meko-cloud", "datapack_id": DATAPACK_ID,
        "recall_tokens_measured": recall_tokens,
        "full_context_tokens_baseline": FULL_CONTEXT_TOKENS,
        "saving_pct": saving,
        "conversations": {"researcher": conv_id, "coder": conv2_id,
                          "reviewer": conv3["id"]},
    }, indent=2))


if __name__ == "__main__":
    main()
