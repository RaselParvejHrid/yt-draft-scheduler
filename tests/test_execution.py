import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch


# Make the project's src directory available to Python.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIRECTORY = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_DIRECTORY))


from curiousee_scheduler import execution
from curiousee_scheduler import journal
from curiousee_scheduler.updates import build_update_plan


VIDEO_ID = "VIDEO_001"

PUBLISH_AT = "2027-01-04T19:00:00+06:00"


def make_document():
    """Create a minimal preschedule document for testing."""

    return {
        "channel": {
            "title": "Test Channel",
            "channel_id": "TEST_CHANNEL",
        },
        "schedule": {
            "timezone": "Asia/Dhaka",
        },
        "videos": [
            {
                "video_id": VIDEO_ID,
                "original_metadata": {
                    "snippet": {
                        "title": "Original title",
                    },
                    "status": {
                        "privacyStatus": "private",
                    },
                },
                "proposed": {
                    "metadata": {
                        # Keep proposed metadata unchanged in this fixture.
                        # These tests focus on execution and recovery, not
                        # metadata editing. The update builder requires a
                        # valid category ID when constructing a YouTube
                        # snippet.
                        "title": "Original title",
                        "description": "",
                        "tags": [],
                        "category_id": "22",
                        "default_language": "en-US",
                    },
                    "settings": {
                        "publish_at": PUBLISH_AT,
                    },
                    "disclosures": {
                        "paid_promotion": False,
                        "ai_assistance_used": True,
                        "contains_synthetic_media": None,
                    },
                },
            }
        ],
    }


def make_private_draft():
    """Simulate an existing private, unscheduled YouTube video."""

    return {
        "id": VIDEO_ID,
        "snippet": {
            "title": "Original title",
            "description": "",
            "tags": [],
            "categoryId": "22",
            "defaultLanguage": "en-US",
        },
        "status": {
            "privacyStatus": "private",
            "license": "youtube",
            "embeddable": True,
            "publicStatsViewable": True,
            "selfDeclaredMadeForKids": False,
        },
    }


def make_scheduled_video():
    """Simulate a video scheduled at the intended publication time."""

    return {
        "id": VIDEO_ID,
        "snippet": {
            "title": "Original title",
            "description": "",
            "tags": [],
            "categoryId": "22",
            "defaultLanguage": "en-US",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": PUBLISH_AT,
            "license": "youtube",
            "embeddable": True,
            "publicStatsViewable": True,
            "selfDeclaredMadeForKids": False,
        },
    }


class TestExecution(unittest.TestCase):

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()

        self.journal_directory = Path(
            self.temporary_directory.name
        )

        self.journal_patch = patch.object(
            journal,
            "JOURNAL_DIR",
            self.journal_directory,
        )

        self.journal_patch.start()

        self.addCleanup(self.journal_patch.stop)
        self.addCleanup(self.temporary_directory.cleanup)

        document = make_document()

        # Build the update using the same production function used by the
        # application. This ensures the plan and its source document agree.
        updates = build_update_plan(document)

        self.plan = {
            "document": document,
            "updates": updates,
            "journal": None,
            "journal_path": None,
            "validation": {
                "valid": True,
                "errors": [],
                "warnings": [],
            },
        }

    def create_existing_journal(self, status=None):
        """Create and optionally transition an execution journal."""

        result = journal.create_execution_journal(
            self.plan["document"]
        )

        if status == "in_progress":
            journal.update_video_state(
                result,
                VIDEO_ID,
                "in_progress",
            )

        elif status == "failed":
            journal.update_video_state(
                result,
                VIDEO_ID,
                "in_progress",
            )

            journal.update_video_state(
                result,
                VIDEO_ID,
                "failed",
                error="Previous attempt failed.",
            )

        self.plan["journal"] = result

        journal.save_execution_journal(result)

        return result

    def test_confirmation_is_required(self):

        with patch.object(
            execution,
            "_get_current_video",
        ) as get_video:

            with self.assertRaises(PermissionError):
                execution.execute_scheduling_plan(
                    self.plan,
                    "YES",
                )

            get_video.assert_not_called()

    def test_successful_scheduling(self):

        with (
            patch.object(
                execution,
                "_get_current_video",
                side_effect=[
                    make_private_draft(),
                    make_scheduled_video(),
                ],
            ),
            patch.object(
                execution,
                "update_video_resource",
            ) as update_video,
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        update_video.assert_called_once()

        self.assertEqual(
            result["results"][0]["status"],
            "succeeded",
        )

        self.assertEqual(
            result["journal"]["videos"][VIDEO_ID]["status"],
            "succeeded",
        )

        self.assertEqual(
            result["summary"]["succeeded"],
            1,
        )

    def test_already_scheduled_video_is_not_updated(self):

        with (
            patch.object(
                execution,
                "_get_current_video",
                return_value=make_scheduled_video(),
            ),
            patch.object(
                execution,
                "update_video_resource",
            ) as update_video,
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        update_video.assert_not_called()

        self.assertEqual(
            result["results"][0]["status"],
            "already_scheduled",
        )

    def test_non_private_video_requires_manual_action(self):

        public_video = {
            "id": VIDEO_ID,
            "status": {
                "privacyStatus": "public",
            },
        }

        with (
            patch.object(
                execution,
                "_get_current_video",
                return_value=public_video,
            ),
            patch.object(
                execution,
                "update_video_resource",
            ) as update_video,
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        update_video.assert_not_called()

        self.assertEqual(
            result["results"][0]["status"],
            "manual_action_required",
        )

    def test_api_error_is_recorded(self):

        with (
            patch.object(
                execution,
                "_get_current_video",
                return_value=make_private_draft(),
            ),
            patch.object(
                execution,
                "update_video_resource",
                side_effect=RuntimeError("Simulated API error"),
            ),
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        self.assertEqual(
            result["results"][0]["status"],
            "failed",
        )

        self.assertEqual(
            result["journal"]["videos"][VIDEO_ID]["status"],
            "failed",
        )

        self.assertIn(
            "Simulated API error",
            result["journal"]["videos"][VIDEO_ID]["last_error"],
        )

    def test_verification_failure_is_recorded(self):

        with (
            patch.object(
                execution,
                "_get_current_video",
                side_effect=[
                    make_private_draft(),
                    {
                        "id": VIDEO_ID,
                        "status": {
                            "privacyStatus": "private",
                            "publishAt": "2027-01-05T19:00:00+06:00",
                        },
                    },
                ],
            ),
            patch.object(
                execution,
                "update_video_resource",
            ),
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        self.assertEqual(
            result["results"][0]["status"],
            "failed",
        )

        self.assertIn(
            "verification failed",
            result["results"][0]["message"].lower(),
        )

    def test_interrupted_operation_is_reconciled(self):

        self.create_existing_journal("in_progress")

        with (
            patch.object(
                execution,
                "_get_current_video",
                return_value=make_scheduled_video(),
            ),
            patch.object(
                execution,
                "update_video_resource",
            ) as update_video,
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        update_video.assert_not_called()

        self.assertEqual(
            result["results"][0]["status"],
            "already_scheduled",
        )

    def test_failed_operation_is_skipped_without_retry_permission(self):

        self.create_existing_journal("failed")

        with (
            patch.object(
                execution,
                "_get_current_video",
            ) as get_video,
            patch.object(
                execution,
                "update_video_resource",
            ) as update_video,
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
            )

        get_video.assert_not_called()
        update_video.assert_not_called()

        self.assertEqual(
            result["results"][0]["status"],
            "skipped",
        )

    def test_failed_operation_can_be_retried_explicitly(self):

        self.create_existing_journal("failed")

        with (
            patch.object(
                execution,
                "_get_current_video",
                side_effect=[
                    make_private_draft(),
                    make_scheduled_video(),
                ],
            ),
            patch.object(
                execution,
                "update_video_resource",
            ) as update_video,
        ):

            result = execution.execute_scheduling_plan(
                self.plan,
                "SCHEDULE",
                retry_failed=True,
            )

        update_video.assert_called_once()

        self.assertEqual(
            result["results"][0]["status"],
            "succeeded",
        )

        self.assertEqual(
            result["journal"]["videos"][VIDEO_ID]["attempts"],
            2,
        )


if __name__ == "__main__":
    unittest.main()
