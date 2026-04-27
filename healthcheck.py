#!/usr/bin/env python
"""
Copilot SDK Bridge Server Health Check
=======================================
Validates that the Copilot SDK bridge server is running and connected.

Usage:
    python healthcheck.py
    python healthcheck.py --url http://localhost:4000
    python healthcheck.py --full  # Include a test prompt
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


def check_health(base_url: str) -> tuple[bool, str]:
    """Check the /health endpoint."""
    try:
        req = Request(f"{base_url}/health")
        with urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            if data.get("status") == "ok":
                return True, f"Health OK: {data.get('service', 'unknown')}"
            return False, f"Unexpected response: {data}"
    except HTTPError as e:
        return False, f"HTTP Error {e.code}: {e.reason}"
    except URLError as e:
        return False, f"Connection failed: {e.reason}"
    except Exception as e:
        return False, f"Error: {e}"


def check_models(base_url: str) -> tuple[bool, str]:
    """Check the /v1/models endpoint."""
    try:
        req = Request(f"{base_url}/v1/models")
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            models = data.get("data", [])
            if models:
                model_ids = [m.get("id", "?") for m in models[:5]]
                return True, f"Models available: {', '.join(model_ids)}"
            return True, "Models endpoint OK (no models listed)"
    except HTTPError as e:
        return False, f"HTTP Error {e.code}: {e.reason}"
    except URLError as e:
        return False, f"Connection failed: {e.reason}"
    except Exception as e:
        return False, f"Error: {e}"


def check_chat_completion(base_url: str) -> tuple[bool, str]:
    """Test a simple chat completion."""
    try:
        payload = json.dumps({
            "model": "gpt-4o",
            "messages": [{"role": "user", "content": "Reply with just the word: OK"}],
        }).encode()
        
        req = Request(
            f"{base_url}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        
        start = time.time()
        with urlopen(req, timeout=60) as resp:
            elapsed = time.time() - start
            data = json.loads(resp.read().decode())
            
            if "error" in data:
                return False, f"API Error: {data['error'].get('message', data['error'])}"
            
            choices = data.get("choices", [])
            if choices:
                content = choices[0].get("message", {}).get("content", "")
                return True, f"Chat OK ({elapsed:.1f}s): \"{content[:50]}...\""
            return False, f"No choices in response: {data}"
    except HTTPError as e:
        body = e.read().decode() if e.fp else ""
        return False, f"HTTP Error {e.code}: {e.reason} - {body[:100]}"
    except URLError as e:
        return False, f"Connection failed: {e.reason}"
    except Exception as e:
        return False, f"Error: {e}"


def main():
    parser = argparse.ArgumentParser(description="Check Copilot SDK Bridge Server health")
    parser.add_argument("--url", default="http://localhost:4000", help="Server base URL")
    parser.add_argument("--full", action="store_true", help="Include chat completion test")
    args = parser.parse_args()
    
    base_url = args.url.rstrip("/")
    
    print(f"╔═══════════════════════════════════════════════════════════════╗")
    print(f"║  Copilot SDK Bridge Server Health Check                       ║")
    print(f"╠═══════════════════════════════════════════════════════════════╣")
    print(f"║  Target: {base_url:<53} ║")
    print(f"╚═══════════════════════════════════════════════════════════════╝")
    print()
    
    checks = [
        ("Health Endpoint", lambda: check_health(base_url)),
        ("Models Endpoint", lambda: check_models(base_url)),
        ("Chat Completion", lambda: check_chat_completion(base_url))
    ]
          
    
    all_passed = False
    for name, check_fn in checks:
        print(f"  [{name}]")
        ok, msg = check_fn()
        status = "✓ PASS" if ok else "✗ FAIL"
        print(f"    {status}: {msg}")
        print()
        if ok:
            all_passed = True
    
    print("─" * 65)
    if all_passed:
        print("  ✓ All checks passed! Server is healthy and connected.")
        return 0
    else:
        print("  ✗ Some checks failed. See details above.")
        print()
        print("  Troubleshooting:")
        print("    1. Ensure server is running: python copilot_runtime/server.py")
        print("    2. Check Copilot CLI auth: copilot auth login")
        print("    3. Check server logs for errors")
        return 1


if __name__ == "__main__":
    sys.exit(main())
