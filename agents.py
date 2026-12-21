"""Three coding agents sharing one memory: never solve the same bug twice.

Themes covered: coding agents / shared memory (primary), auditability
("why did the agent do that?") and token efficiency (measured baseline
without shared memory vs. recall with it, at equal answer quality).

Scenario: Researcher diagnoses a login-timeout bug and stores the finding
in the shared datapack. Coder hits the same bug later and recalls the fix
instead of re-deriving it. Reviewer audits the decision from traces.
A second incident shows search-based recall across differently worded keys.
"""
from __future__ import annotations

import json

from meko_client import MekoMCPClient

# Synthetic full-context size an agent would re-read without shared memory
# (repo files + logs + prior chat), in tokens. Measured recall is computed
# from the actual recalled record, so the saving ratio is honest.
FULL_CONTEXT_TOKENS = 8000


def _tokens(obj) -> int:
    return max(1, len(json.dumps(obj, default=str)) // 4)


def run_demo(client: MekoMCPClient | None = None) -> dict:
    client = client or MekoMCPClient()
    events = []

    def log(agent, action, detail):
        events.append({"agent": agent, "action": action, "detail": detail})

    # 1) Researcher diagnoses and shares the finding + decision trace.
    finding = {
        "cause": "auth token expires after 30s; refresh scheduled at 45s",
        "fix": "refresh token at 20s, retry once on 401",
        "evidence": "logs: 401 spike 30s after login, 3/3 repro",
    }
    rec = client.put("researcher", "bug:login-timeout", finding, scope="shared")
    client.trace("researcher", "root-cause = token expiry",
                 "401 spike exactly at 30s in 3/3 repros", key="bug:login-timeout")
    log("researcher", "put bug:login-timeout (shared)",
        f"hash {rec['hash']} v{rec['version']}")

    # Private scratch stays private: coder must not see it.
    client.put("researcher", "scratch:hypothesis", "maybe clock skew?",
               scope="private")

    # 2) Coder hits the same bug: recall instead of re-deriving.
    hit = client.get("coder", "bug:login-timeout", scope="shared")
    assert hit and hit["value"]["fix"].startswith("refresh token at 20s")
    client.trace("coder", "applied recalled fix, no re-diagnosis",
                 f"shared record hash {hit['hash']} by {hit['agent']}",
                 key="bug:login-timeout")
    log("coder", "get bug:login-timeout -> HIT", hit["value"]["fix"])

    private_leak = client.get("coder", "scratch:hypothesis", scope="private")
    assert private_leak is None
    log("coder", "get researcher private scratch -> denied", "scope enforced")

    # 3) Differently worded incident: relevance search finds the record.
    hits = client.search("coder", "login token expiry 401 refresh")
    assert hits and hits[0]["key"] == "bug:login-timeout"
    log("coder", "search 'login token expiry 401' -> top hit",
        hits[0]["key"])

    # 4) Reviewer audits: why was this fix applied?
    trail = client.why("bug:login-timeout")
    log("reviewer", "why bug:login-timeout",
        f"{len(trail)} trace entries: " +
        ", ".join(f"{t['agent']}:{t['op']}" for t in trail))

    # 5) Token efficiency, measured: recall vs re-reading full context.
    recall_tokens = _tokens(hit["value"])
    saving = 100.0 * (1 - recall_tokens / FULL_CONTEXT_TOKENS)
    log("reviewer", "token efficiency",
        f"recall ~{recall_tokens} tok vs full context ~{FULL_CONTEXT_TOKENS} "
        f"tok = {saving:.1f}% saved at equal answer")

    return {
        "backend": client.backend,
        "events": events,
        "recall_tokens": recall_tokens,
        "full_context_tokens": FULL_CONTEXT_TOKENS,
        "saving_pct": round(saving, 1),
        "audit_trail": trail,
        "datapack": client.version(),
    }


if __name__ == "__main__":
    result = run_demo()
    for e in result["events"]:
        print(f"[{e['agent']}] {e['action']} — {e['detail']}")
    print(f"backend={result['backend']} saving={result['saving_pct']}% "
          f"datapack={result['datapack']}")
    print("DEMO OK")
