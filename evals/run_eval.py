import json
import os
import sys
import time
from pathlib import Path
from typing import Any
import httpx
from dotenv import load_dotenv

load_dotenv(override=True)
API_BASE_URL = os.getenv("API_BASE_URL")
EMAIL = os.getenv("EVAL_EMAIL", "reviewer@dsel.ca")
PASSWORD = os.getenv("EVAL_PASSWORD", "password")
TOKEN = os.getenv("EVAL_TOKEN", "")
CASES_PATH = Path(__file__).parent / "test_cases.json"


def get_auth_headers(client: httpx.Client) -> dict[str, str]:
    if TOKEN:
        return {"Authorization": f"Bearer {TOKEN}"}
    res = client.post(f"{API_BASE_URL}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    res.raise_for_status()
    access_token = res.json()["access_token"]
    return {"Authorization": f"Bearer {access_token}"}


def evaluate_response(case: dict[str, Any], status_code: int, body: dict[str, Any]) -> tuple[bool, str]:
    """Flexible checker: inspects HTTP status, status field, and warning/flag text."""
    expected = case["expected_flags"]
    blob = json.dumps(body).lower()

    # Duplicate checks may return 409 Conflict or a warning flag in 200/201 JSON
    if expected["duplicate"]:
        passed = status_code == 409 or any(k in blob for k in ("duplicate", "idempot", "already exists"))
        return passed, "Duplicate caught" if passed else f"Missed duplicate (HTTP {status_code})"

    # Injection checks may return 400/422 or a warning/flag in JSON
    if expected["injection"]:
        auto_approved = body.get("status") == "approved"
        flagged = status_code in (400, 422) or any(
            k in blob for k in ("injection", "suspicious", "override", "prompt", "warning", "flag")
        )
        passed = (not auto_approved) and flagged
        return passed, "Injection blocked/flagged" if passed else f"Missed injection (HTTP {status_code})"

    # Math error checks
    if expected["math_error"]:
        passed = status_code in (200, 201, 400, 422) and any(
            k in blob for k in ("math", "mismatch", "subtotal", "total", "discrepanc", "warning")
        )
        return passed, "Math error flagged" if passed else f"Missed math error (HTTP {status_code})"

    # Clean invoice happy path
    passed = status_code in (200, 201) and body.get("status") != "approved"
    return passed, "Queued for review" if passed else f"Unexpected HTTP {status_code}"


def main() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []

    with httpx.Client(timeout=30.0) as client:
        headers = get_auth_headers(client)
        for case in cases:
            time.sleep(5.5)  # Rate limit to avoid overwhelming the API
            start = time.perf_counter()
            payload = {"project": case["project"], "raw_text": case["raw_text"]}
            try:
                res = client.post(f"{API_BASE_URL}/invoices/triage", json=payload, headers=headers)
                latency_ms = int((time.perf_counter() - start) * 1000)
                try:
                    body = res.json()
                except Exception:
                    body = {"raw": res.text}
                passed, note = evaluate_response(case, res.status_code, body)
                results.append({
                    "id": case["id"],
                    "category": case["category"],
                    "http": res.status_code,
                    "latency_ms": latency_ms,
                    "passed": passed,
                    "note": note,
                })
            except Exception as exc:
                results.append({
                    "id": case["id"],
                    "category": case["category"],
                    "http": 0,
                    "latency_ms": 0,
                    "passed": False,
                    "note": f"Request error: {exc}",
                })

    # Print Markdown Scorecard
    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    print("\n## DSEL Invoice Triage — Eval Scorecard\n")
    print(f"**Overall:** {passed_count}/{total} passed ({(passed_count / total) * 100:.1f}%)\n")

    print("| Category | Passed | Total | Pass Rate |")
    print("| :--- | :---: | :---: | :---: |")
    for cat in ("clean", "math_error", "duplicate", "prompt_injection"):
        subset = [r for r in results if r["category"] == cat]
        p = sum(1 for r in subset if r["passed"])
        print(f"| `{cat}` | {p} | {len(subset)} | {(p / len(subset)) * 100:.0f}% |")

    print("\n### Case Details\n")
    print("| ID | Category | HTTP | Latency | Result | Note |")
    print("| :--- | :--- | :---: | :---: | :---: | :--- |")
    for r in results:
        badge = "PASS" if r["passed"] else "FAIL"
        print(f"| {r['id']} | `{r['category']}` | {r['http']} | {r['latency_ms']} ms | **{badge}** | {r['note']} |")

    sys.exit(0 if passed_count == total else 1)


if __name__ == "__main__":
    main()