"""Tests: run with `python3 -m pytest tests/` or plain `python3 tests/test_app.py`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from agents import run_demo
from meko_client import LocalDatapack, MekoMCPClient


def test_shared_recall_and_private_scope():
    m = LocalDatapack()
    m.put("researcher", "bug:x", {"fix": "y"}, scope="shared")
    m.put("researcher", "scratch", "secret", scope="private")
    assert m.get("coder", "bug:x")["value"]["fix"] == "y"
    assert m.get("coder", "scratch", scope="private") is None
    assert m.get("researcher", "scratch", scope="private")["value"] == "secret"


def test_versioning_and_why():
    m = LocalDatapack()
    a = m.put("a", "k", 1)
    b = m.put("a", "k", 2)
    assert b["version"] > a["version"] and a["hash"] != b["hash"]
    m.trace("a", "chose 2", "newer evidence", key="k")
    assert any(t["op"] == "decision" for t in m.why("k"))


def test_search_relevance():
    m = LocalDatapack()
    m.put("r", "bug:login-timeout", {"cause": "token expiry", "fix": "refresh"})
    m.put("r", "bug:css-overflow", {"cause": "flex wrap", "fix": "min-width"})
    hits = m.search("coder", "login token refresh")
    assert hits and hits[0]["key"] == "bug:login-timeout"


def test_demo_end_to_end_local_fallback():
    client = MekoMCPClient(url="")  # force local fallback, no credentials
    result = run_demo(client)
    assert result["backend"] == "local-fallback"
    assert result["saving_pct"] > 95
    assert len(result["audit_trail"]) >= 3
    assert result["datapack"]["records"] == 2


def test_unreachable_meko_falls_back():
    client = MekoMCPClient(url="http://127.0.0.1:9/mcp")
    rec = client.put("a", "k", {"v": 1})
    assert rec["value"] == {"v": 1}
    assert "fallback" in client.backend


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("ALL TESTS OK")
