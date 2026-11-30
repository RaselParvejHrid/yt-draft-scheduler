"""Test scheduling preparation, recovery, and confirmation."""

import sys
import unittest

from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from curiousee_scheduler.scheduler import (
    SchedulingPreflightError,
    _build_recovery_actions,
    _validate_journal_matches_preschedule,
    confirm_scheduling,
    format_scheduling_summary,
    prepare_scheduling_run,
)


class TestSchedulingPreflight(unittest.TestCase):

    def setUp(self):
        self.document = {
            "channel": {
                "title": "Curiousee",
                "channel_id": "TEST_CHANNEL_ID",
            },
            "schedule": {
                "timezone": "Asia/Dhaka",
            },
            "videos": [
                {
                    "video_id": "TEST_VIDEO_ID_123",
                    "original_metadata": {
                        "snippet": {
                            "title": "001 - Original title"
                        }
                    },
                    "proposed": {
                        "metadata": {
                            "title": "001 - Test video",
                        },
                        "settings": {
                            "publish_at": "2027-01-04T19:00:00+06:00",
                        },
                        "disclosures": {
                            "ai_assistance_used": True,
                            "contains_synthetic_media": None,
                        },
                    },
                }
            ],
        }

        self.updates = [
            {
                "video_id": "TEST_VIDEO_ID_123",
                "parts": ["status"],
                "changed_metadata_fields": [],
            }
        ]

        self.validation = {
            "valid": True,
            "errors": [],
            "warnings": [],
        }

    @patch("curiousee_scheduler.scheduler.build_update_plan")
    @patch("curiousee_scheduler.scheduler.load_preschedule")
    @patch("curiousee_scheduler.scheduler.validate_preschedule")
    def test_successful_preflight(
        self,
        mock_validate,
        mock_load,
        mock_build,
    ):
        mock_validate.return_value = self.validation
        mock_load.return_value = self.document
        mock_build.return_value = self.updates

        plan = prepare_scheduling_run()

        self.assertEqual(len(plan["updates"]), 1)
        self.assertEqual(
            plan["recovery_actions"]["TEST_VIDEO_ID_123"],
            "schedule",
        )

        mock_validate.assert_called_once()
        mock_load.assert_called_once()
        mock_build.assert_called_once_with(self.document)

    @patch("curiousee_scheduler.scheduler.build_update_plan")
    @patch("curiousee_scheduler.scheduler.load_preschedule")
    @patch("curiousee_scheduler.scheduler.validate_preschedule")
    def test_failed_validation_stops_preflight(
        self,
        mock_validate,
        mock_load,
        mock_build,
    ):
        mock_validate.return_value = {
            "valid": False,
            "errors": ["Channel mismatch."],
            "warnings": [],
        }

        with self.assertRaises(SchedulingPreflightError):
            prepare_scheduling_run()

        mock_load.assert_not_called()
        mock_build.assert_not_called()

    @patch("curiousee_scheduler.scheduler.build_update_plan")
    @patch("curiousee_scheduler.scheduler.load_preschedule")
    @patch("curiousee_scheduler.scheduler.validate_preschedule")
    def test_mismatched_update_count_is_rejected(
        self,
        mock_validate,
        mock_load,
        mock_build,
    ):
        mock_validate.return_value = self.validation
        mock_load.return_value = self.document
        mock_build.return_value = []

        with self.assertRaises(RuntimeError):
            prepare_scheduling_run()

    def test_confirmation_requires_exact_word(self):
        self.assertTrue(confirm_scheduling("SCHEDULE"))
        self.assertTrue(confirm_scheduling(" SCHEDULE "))
        self.assertFalse(confirm_scheduling("yes"))
        self.assertFalse(confirm_scheduling("schedule"))
        self.assertFalse(confirm_scheduling(""))

    def test_summary_contains_important_information(self):
        plan = {
            "document": self.document,
            "updates": self.updates,
        }

        summary = format_scheduling_summary(plan)

        self.assertIn("Curiousee", summary)
        self.assertIn("TEST_VIDEO_ID_123", summary)
        self.assertIn("Asia/Dhaka", summary)
        self.assertIn("MANUAL YOUTUBE STUDIO ACTION", summary)
        self.assertIn("No operation should publish a video immediately.", summary)


class TestRecoveryActions(unittest.TestCase):

    def setUp(self):
        self.updates = [
            {"video_id": "VIDEO_PENDING"},
            {"video_id": "VIDEO_SUCCESS"},
            {"video_id": "VIDEO_ALREADY"},
            {"video_id": "VIDEO_PROGRESS"},
            {"video_id": "VIDEO_FAILED"},
            {"video_id": "VIDEO_MANUAL"},
        ]

    def test_each_journal_state_has_correct_recovery_action(self):

        journal = {
            "videos": {
                "VIDEO_PENDING": {"status": "pending"},
                "VIDEO_SUCCESS": {"status": "succeeded"},
                "VIDEO_ALREADY": {"status": "already_scheduled"},
                "VIDEO_PROGRESS": {"status": "in_progress"},
                "VIDEO_FAILED": {"status": "failed"},
                "VIDEO_MANUAL": {"status": "manual_action_required"},
            }
        }

        actions = _build_recovery_actions(
            self.updates,
            journal,
        )

        self.assertEqual(actions["VIDEO_PENDING"], "schedule")
        self.assertEqual(actions["VIDEO_SUCCESS"], "already_completed")
        self.assertEqual(actions["VIDEO_ALREADY"], "already_completed")
        self.assertEqual(actions["VIDEO_PROGRESS"], "reconcile_required")
        self.assertEqual(actions["VIDEO_FAILED"], "investigation_required")
        self.assertEqual(actions["VIDEO_MANUAL"], "investigation_required")

    def test_completed_videos_are_not_scheduled_again(self):

        journal = {
            "videos": {
                "VIDEO_PENDING": {"status": "succeeded"},
                "VIDEO_SUCCESS": {"status": "succeeded"},
                "VIDEO_ALREADY": {"status": "already_scheduled"},
                "VIDEO_PROGRESS": {"status": "succeeded"},
                "VIDEO_FAILED": {"status": "succeeded"},
                "VIDEO_MANUAL": {"status": "succeeded"},
            }
        }

        actions = _build_recovery_actions(
            self.updates,
            journal,
        )

        self.assertTrue(
            all(
                action == "already_completed"
                for action in actions.values()
            )
        )

    def test_unknown_journal_state_is_rejected(self):

        journal = {
            "videos": {
                "VIDEO_PENDING": {"status": "unknown"},
            }
        }

        with self.assertRaises(SchedulingPreflightError):
            _build_recovery_actions(
                self.updates[:1],
                journal,
            )

    def test_missing_video_in_journal_is_rejected(self):

        journal = {
            "videos": {}
        }

        # A missing journal entry is a scheduling preflight failure.
        # This is the application's deliberate, domain-specific exception.
        with self.assertRaises(SchedulingPreflightError):
            _build_recovery_actions(
                self.updates[:1],
                journal,
            )


class TestJournalMatching(unittest.TestCase):

    def setUp(self):
        self.document = {
            "channel": {
                "channel_id": "CHANNEL_A",
            },
            "schedule": {
                "timezone": "Asia/Dhaka",
            },
            "videos": [
                {
                    "video_id": "VIDEO_001",
                    "original_metadata": {
                        "snippet": {
                            "title": "Original title",
                        }
                    },
                    "proposed": {
                        "metadata": {
                            "title": "Proposed title",
                        },
                        "settings": {
                            "publish_at": "2027-01-04T19:00:00+06:00",
                        },
                    },
                }
            ],
        }

    def test_journal_for_another_channel_is_rejected(self):

        journal = {
            "channel_id": "CHANNEL_B",
        }

        with self.assertRaises(SchedulingPreflightError):
            _validate_journal_matches_preschedule(
                self.document,
                journal,
            )

    def test_invalid_journal_is_rejected(self):

        with self.assertRaises(SchedulingPreflightError):
            _validate_journal_matches_preschedule(
                self.document,
                None,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
