#!/usr/bin/env python3
"""Dispatch one missing article-recovery attempt after GitHub misses its crons.

This controller performs no model work. It checks the current release, all
relevant workflow runs, and the day's attempt history before dispatching.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = {"queued", "in_progress", "waiting", "requested", "pending", "action_required"}
RECOVERY = "recover-article-bodies.yml"
OTHER_WORK = (
    "weekly-observatory.yml",
    "resume-full-body-relationship-results.yml",
    "enrich-new-brief-article-bodies.yml",
    "publish-observatory-release.yml",
)


def decision(now: datetime, current_release: str, expected_release: str,
             recovery_runs: list[dict], other_runs: list[dict]) -> str:
    now = now.astimezone(timezone.utc)
    if now.weekday() not in {1, 2, 4} or now.hour < 11:
        return "outside_recovery_window"
    if current_release != expected_release:
        return "current_release_not_ready"
    if any(run.get("status") in ACTIVE for run in recovery_runs + other_runs):
        return "release_work_active"
    today = now.date()
    todays = [run for run in recovery_runs
              if datetime.fromisoformat(run["created_at"].replace("Z", "+00:00")).date() == today
              and run.get("event") in {"schedule", "workflow_dispatch"}]
    if any(run.get("conclusion") != "startup_failure" for run in todays):
        return "recovery_already_attempted"
    if len(todays) >= 2:
        return "repeated_startup_failure"
    return "dispatch_missing_recovery"


def github_json(url: str, token: str, payload: dict | None = None) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(url, data=body, method="POST" if body is not None else "GET",
                      headers={
                          "Accept": "application/vnd.github+json",
                          "Authorization": f"Bearer {token}",
                          "X-GitHub-Api-Version": "2026-03-10",
                          **({"Content-Type": "application/json"} if body else {}),
                      })
    with urlopen(request, timeout=20) as response:
        raw = response.read()
    return json.loads(raw) if raw else {}


def main() -> int:
    token = os.environ["GITHUB_TOKEN"]
    base = (f'https://api.github.com/repos/{os.environ["GITHUB_REPOSITORY"]}'
            '/actions/workflows/')
    def runs(name: str) -> list[dict]:
        result = github_json(base + name + "/runs?per_page=100", token)
        if not isinstance(result.get("workflow_runs"), list):
            raise ValueError(f"GitHub did not return {name} runs")
        return result["workflow_runs"]

    now = datetime.now(timezone.utc)
    current = json.loads((ROOT / "data/releases/current.json").read_text())["release_id"]
    last_sunday = now.date() - timedelta(days=now.weekday() + 1)
    week = last_sunday.isocalendar()
    expected = f"{week.year}-W{week.week:02d}"
    recovery = runs(RECOVERY)
    other = [run for name in OTHER_WORK for run in runs(name)]
    result = decision(now, current, expected, recovery, other)
    if result == "dispatch_missing_recovery":
        github_json(base + RECOVERY + "/dispatches", token, {"ref": "main",
                    "inputs": {"release_id": current, "retry_mode": "retryable"}})
    print(json.dumps({"decision": result, "release_id": current,
                      "expected_release": expected,
                      "recovery_run_ids_today": [r["id"] for r in recovery
                          if r.get("created_at", "").startswith(now.date().isoformat())]},
                     sort_keys=True))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as out:
            out.write(f"## Article recovery watchdog\\n\\n{result} for {current}.\\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
