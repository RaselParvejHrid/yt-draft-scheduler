
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from curiousee_scheduler import journal


def make_preschedule():
    """Create a small preschedule document for testing."""

    return {
        "channel": {
            "channel_id": "TEST_CHANNEL"
        },
        "videos": [
            {
                "video_id": "VIDEO_001",
                "original_metadata": {
                    "snippet": {
                        "title": "001 Original title"
                    }
                },
                "proposed": {
                    "metadata": {
                        "title": "001 Proposed title"
                    },
                    "settings": {
                        "publish_at": "2026-12-02T19:00:00+06:00"
                    }
                }
            },
            {
                "video_id": "VIDEO_002",
                "original_metadata": {
                    "snippet": {
                        "title": "002 Original title"
                    }
                },
                "proposed": {
                    "metadata": {
                        "title": "002 Proposed title"
                    },
                    "settings": {
                        "publish_at": "2026-12-04T19:00:00+06:00"
                    }
                }
            }
        ]
    }


class TestExecutionJournal(unittest.TestCase):

    def setUp(self):
        self.document = make_preschedule()

    def test_create_journal(self):
        result = journal.create_execution_journal(
            self.document
        )

        self.assertEqual(
            result["channel_id"],
            "TEST_CHANNEL",
        )

        self.assertEqual(
            len(result["videos"]),
            2,
        )

        self.assertEqual(
            result["videos"]["VIDEO_001"]["status"],
            "pending",
        )

        self.assertEqual(
            result["videos"]["VIDEO_001"]["attempts"],
            0,
        )

    def test_journal_uses_permanent_video_ids(self):
        result = journal.create_execution_journal(
            self.document
        )

        self.assertIn(
            "VIDEO_001",
            result["videos"],
        )

        self.assertIn(
            "VIDEO_002",
            result["videos"],
        )

    def test_fingerprint_changes_when_preschedule_changes(self):
        first = journal.create_execution_journal(
            self.document
        )

        modified_document = make_preschedule()
        modified_document["videos"][0]["proposed"][
            "metadata"
        ]["title"] = "A different title"

        second = journal.create_execution_journal(
            modified_document
        )

        self.assertNotEqual(
            first["preschedule_fingerprint"],
            second["preschedule_fingerprint"],
        )

    def test_update_video_state(self):
        result = journal.create_execution_journal(
            self.document
        )

        journal.update_video_state(
            result,
            "VIDEO_001",
            "in_progress",
        )

        entry = result["videos"]["VIDEO_001"]

        self.assertEqual(
            entry["status"],
            "in_progress",
        )

        self.assertEqual(
            entry["attempts"],
            1,
        )

    
def test_attempt_counter_increments_on_each_attempt(self):
    result = journal.create_execution_journal(
        self.document
    )

    journal.update_video_state(
        result,
        "VIDEO_001",
        "in_progress",
    )

    journal.update_video_state(
        result,
        "VIDEO_001",
        "failed",
        error="Temporary API error",
    )

    journal.update_video_state(
        result,
        "VIDEO_001",
        "in_progress",
        allow_retry=True,
    )

    self.assertEqual(
        result["videos"]["VIDEO_001"]["attempts"],
        2,
    )


    
def test_api_response_is_summarized(self):
    result = journal.create_execution_journal(
        self.document
    )

    response = {
        "id": "VIDEO_001",
        "snippet": {
            "title": "001 Proposed title",
            "description": "Description",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": "2026-12-02T13:00:00Z",
        },
        "unneeded_field": "Should not be stored",
    }

    journal.update_video_state(
        result,
        "VIDEO_001",
        "in_progress",
    )

    journal.update_video_state(
        result,
        "VIDEO_001",
        "succeeded",
        api_response=response,
    )

    saved_response = (
        result["videos"]["VIDEO_001"]["api_response"]
    )

    self.assertEqual(
        saved_response["video_id"],
        "VIDEO_001",
    )

    self.assertEqual(
        saved_response["privacy_status"],
        "private",
    )

    self.assertNotIn(
        "unneeded_field",
        saved_response,
    )

    
    
    def test_unknown_video_is_rejected(self):
        result = journal.create_execution_journal(
            self.document
        )

        with self.assertRaises(KeyError):
            journal.update_video_state(
                result,
                "UNKNOWN_VIDEO",
                "in_progress",
            )

    def test_invalid_state_is_rejected(self):
        result = journal.create_execution_journal(
            self.document
        )

        with self.assertRaises(ValueError):
            journal.update_video_state(
                result,
                "VIDEO_001",
                "unknown_state",
            )

    def test_save_and_load_journal(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_path = Path(temporary_directory)

            with patch.object(
                journal,
                "JOURNAL_DIR",
                temporary_path,
            ):
                result = journal.create_execution_journal(
                    self.document
                )

                saved_path = journal.save_execution_journal(
                    result
                )

                self.assertTrue(saved_path.is_file())

                loaded = journal.load_execution_journal(
                    saved_path
                )

                self.assertEqual(
                    loaded["run_id"],
                    result["run_id"],
                )

                self.assertEqual(
                    loaded["channel_id"],
                    "TEST_CHANNEL",
                )

                self.assertEqual(
                    loaded["videos"]["VIDEO_001"]["status"],
                    "pending",
                )

    def test_save_updates_existing_journal(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_path = Path(temporary_directory)

            with patch.object(
                journal,
                "JOURNAL_DIR",
                temporary_path,
            ):
                result = journal.create_execution_journal(
                    self.document
                )

                saved_path = journal.save_execution_journal(
                    result
                )

                journal.update_video_state(
                    result,
                    "VIDEO_001",
                    "in_progress",
                )

                journal.save_execution_journal(result)

                loaded = journal.load_execution_journal(
                    saved_path
                )

                self.assertEqual(
                    loaded["videos"]["VIDEO_001"]["status"],
                    "in_progress",
                )

                self.assertEqual(
                    loaded["videos"]["VIDEO_001"]["attempts"],
                    1,
                )

    def test_duplicate_video_ids_are_rejected(self):
        document = make_preschedule()
        document["videos"].append(
            document["videos"][0].copy()
        )

        with self.assertRaises(ValueError):
            journal.create_execution_journal(document)

    def test_invalid_run_id_is_rejected(self):
        with self.assertRaises(ValueError):
            journal.get_journal_path(
                "../../unexpected"
            )


if __name__ == "__main__":
    unittest.main()
