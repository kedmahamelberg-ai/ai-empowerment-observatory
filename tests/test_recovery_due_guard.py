import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from recovery_due_guard import prior_attempt


class RecoveryDueGuardTests(unittest.TestCase):
    def setUp(self):
        self.current = {
            "id": 22, "event": "schedule",
            "created_at": "2026-12-11T10:17:00Z", "status": "in_progress",
        }

    def test_primary_or_manual_attempt_prevents_fallback(self):
        for event, status in (("schedule", "in_progress"),
                              ("workflow_dispatch", "completed")):
            with self.subTest(event=event, status=status):
                prior = {
                    "id": 21, "event": event,
                    "created_at": "2026-12-11T03:37:00Z", "status": status,
                }
                self.assertEqual(prior_attempt([self.current, prior], 22), prior)

    def test_startup_failure_without_jobs_allows_guarded_recovery(self):
        failed = {
            "id": 21, "event": "schedule", "status": "completed",
            "conclusion": "startup_failure", "created_at": "2026-12-11T03:37:00Z",
        }
        self.assertIsNone(prior_attempt([self.current, failed], 22))

    def test_next_due_window_remains_eligible(self):
        old = {
            "id": 20, "event": "schedule",
            "created_at": "2026-12-10T17:00:00Z", "status": "completed",
        }
        self.assertIsNone(prior_attempt([self.current, old], 22))

    def test_missing_current_run_fails_closed(self):
        with self.assertRaises(ValueError):
            prior_attempt([], 22)


if __name__ == "__main__":
    unittest.main()
