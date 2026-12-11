import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ensure_article_recovery as recovery
from ensure_article_recovery import decision


class ArticleRecoveryWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 11, 11, 7, tzinfo=timezone.utc)

    def test_missing_due_attempt_is_dispatched(self):
        self.assertEqual(decision(self.now, "2026-W49", "2026-W49", [], []),
                         "dispatch_missing_recovery")

    def test_existing_or_active_attempt_is_not_duplicated(self):
        for run in (
            {"id": 1, "event": "schedule", "status": "in_progress",
             "created_at": "2026-12-11T03:37:00Z"},
            {"id": 2, "event": "workflow_dispatch", "status": "completed",
             "conclusion": "failure", "created_at": "2026-12-11T10:30:00Z"},
        ):
            with self.subTest(run=run):
                self.assertNotEqual(
                    decision(self.now, "2026-W49", "2026-W49", [run], []),
                    "dispatch_missing_recovery")

    def test_one_startup_failure_can_be_recovered_once(self):
        failed = {"id": 1, "event": "schedule", "status": "completed",
                  "conclusion": "startup_failure",
                  "created_at": "2026-12-11T03:37:00Z"}
        self.assertEqual(decision(self.now, "2026-W49", "2026-W49", [failed], []),
                         "dispatch_missing_recovery")
        self.assertEqual(decision(self.now, "2026-W49", "2026-W49", [failed, {**failed, "id": 2, "created_at": "2026-12-11T10:17:00Z"}], []),
                         "repeated_startup_failure")

    def test_dispatch_uses_retryable_mode_only(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data/releases").mkdir(parents=True)
            (root / "data/releases/current.json").write_text(
                json.dumps({"release_id": "2026-W49"}))
            calls = []
            def api(url, token, payload=None):
                calls.append((url, payload))
                return {"workflow_runs": []} if payload is None else {}
            with patch.object(recovery, "ROOT", root), patch.object(
                    recovery, "github_json", side_effect=api), patch.object(
                    recovery, "datetime") as clock, patch.dict(
                    "os.environ", {"GITHUB_TOKEN": "test",
                                   "GITHUB_REPOSITORY": "owner/repo"}):
                clock.now.return_value = self.now
                self.assertEqual(recovery.main(), 0)
            dispatches = [body for _, body in calls if body is not None]
            self.assertEqual(dispatches, [{"ref": "main", "inputs": {
                "release_id": "2026-W49", "retry_mode": "retryable"}}])

    def test_unready_release_and_other_active_work_hold(self):
        self.assertEqual(decision(self.now, "2026-W48", "2026-W49", [], []),
                         "current_release_not_ready")
        self.assertEqual(
            decision(self.now, "2026-W49", "2026-W49", [],
                     [{"status": "in_progress"}]), "release_work_active")
        self.assertEqual(
            decision(datetime(2026, 12, 10, 11, tzinfo=timezone.utc),
                     "2026-W49", "2026-W49", [], []),
            "outside_recovery_window")


if __name__ == "__main__":
    unittest.main()
