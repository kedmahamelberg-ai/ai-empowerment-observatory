#!/usr/bin/env python3
"""Skip a delayed scheduled recovery when another attempt already started.

The fallback cron exists because GitHub has delivered the primary recovery
hours late. This guard fails closed on API errors and never starts a model job.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

WINDOW = timedelta(hours=16)


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def prior_attempt(runs: list[dict], current_id: int) -> dict | None:
    current = next((run for run in runs if run.get("id") == current_id), None)
    if current is None:
        raise ValueError("Current recovery run is missing from GitHub's run list")
    anchor = timestamp(current["created_at"])
    for run in runs:
        if (run.get("id") == current_id or
                run.get("event") not in {"schedule", "workflow_dispatch"} or
                run.get("conclusion") == "startup_failure"):
            # No job began, so a later guarded opportunity is safe.
            continue
        created = timestamp(run["created_at"])
        if anchor - WINDOW <= created <= anchor:
            return run
    return None


def github_runs(repository: str, token: str) -> list[dict]:
    url = (f"https://api.github.com/repos/{repository}/actions/workflows/"
           "recover-article-bodies.yml/runs?per_page=100")
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2026-03-10",
    })
    with urlopen(request, timeout=20) as response:
        payload = json.load(response)
    if not isinstance(payload.get("workflow_runs"), list):
        raise ValueError("GitHub did not return recovery runs")
    return payload["workflow_runs"]


def main() -> int:
    should_run = True
    prior = prior_attempt(github_runs(os.environ["GITHUB_REPOSITORY"],
                                      os.environ["GITHUB_TOKEN"]),
                          int(os.environ["GITHUB_RUN_ID"]))
    should_run = prior is None
    if prior is not None:
        print(f"Recovery already attempted in the 16-hour window: run {prior['id']}.")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"should_run={str(should_run).lower()}\n")
    print("Scheduled recovery may proceed." if should_run else "Skipping duplicate recovery.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
