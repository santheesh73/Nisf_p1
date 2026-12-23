"""End-to-end smoke test for a running stack (stdlib only).

    docker compose up -d --build --wait
    python scripts/smoke_stack.py [http://127.0.0.1:5173] [--check-rate-limit]

--check-rate-limit proves spoofed IPs can't dodge the login limit; it locks your IP out of login for minutes.

Goes through the SPA's nginx proxy, so it covers nginx -> API -> Redis/Celery -> worker -> MongoDB.
"""

import json
import sys
import time
import urllib.error
import urllib.request
import uuid

ARGS = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
BASE = (ARGS[0] if ARGS else "http://127.0.0.1:5173").rstrip("/")
JOB_DEADLINE_SECONDS = 60


def call(method: str, path: str, body: dict | None = None, token: str | None = None, **headers: str) -> tuple[int, dict]:
    request = urllib.request.Request(
        f"{BASE}{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {}), **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def expect(condition: bool, label: str, detail: object = "") -> None:
    print(("PASS" if condition else "FAIL"), label, "" if condition else detail, flush=True)
    if not condition:
        sys.exit(1)


def main() -> None:
    with urllib.request.urlopen(f"{BASE}/some/client/route", timeout=15) as page:
        expect(page.status == 200 and b'id="root"' in page.read(), "SPA fallback serves index.html")

    status, session = call(
        "POST",
        "/api/v1/auth/register",
        {"email": f"smoke-{uuid.uuid4().hex[:8]}@example.com", "password": "violet-harbor-42", "name": "Stack Check"},
    )
    expect(status == 200, "register", session)
    token = session["access_token"]

    status, job = call(
        "POST",
        "/api/v1/optimize",
        {"text": "Launch our AI analytics platform for small teams.", "max_iterations": 2},
        token,
    )
    expect(status == 202, "optimize returns 202", job)

    deadline = time.monotonic() + JOB_DEADLINE_SECONDS
    state: dict = {}
    while time.monotonic() < deadline:
        _, state = call("GET", f"/api/v1/jobs/{job['job_id']}/status", token=token)
        if state.get("status") in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.5)
    expect(state.get("status") == "completed", "Celery worker completes the job", state)

    _, result = call("GET", f"/api/v1/jobs/{job['job_id']}/result", token=token)
    expect(bool((result.get("best_variant") or {}).get("content")), "result has a best variant", result)

    status, _ = call("POST", "/api/v1/auth/logout", token=token)
    expect(status == 204, "logout")
    status, _ = call("GET", "/api/v1/auth/me", token=token)
    expect(status == 401, "token is revoked after logout")

    if "--check-rate-limit" in sys.argv:
        guess = {"email": "nobody@example.com", "password": "wrong-password"}
        codes = [
            call("POST", "/api/v1/auth/login", guess, **{"X-Forwarded-For": f"203.0.113.{i}"})[0] for i in range(12)
        ]
        expect(codes[0] == 401 and codes[-1] == 429, "spoofed IPs do not dodge the login limit", codes)


if __name__ == "__main__":
    main()
