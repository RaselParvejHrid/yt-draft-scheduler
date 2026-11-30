
"""Tests for safe preschedule generation."""

import json
import tempfile
import unittest
from datetime import datetime, time
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from curiousee_scheduler import preschedule


class TestPrescheduleGeneration(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.temp_path = Path(self.temp_dir.name)
        self.timezone = ZoneInfo("Asia/Dhaka")

        self.config = {
            "timezone": "Asia/Dhaka",
            "publishing_days": [0, 2, 4],
            "publishing_time": "19:00",
            "default_disclosures": {
                "paid_promotion": False,
                "ai_assistance_used": True,
                "contains_synthetic_media": True,
            },
            "_timezone_object": self.timezone,
            "_time_object": time(19, 0),
        }

        self.draft_video = {
            "id": "VIDEO123",
            "snippet": {
                "title": "001 - Test Video",
                "description": "Original description",
                "tags": ["original", "tags"],
                "categoryId": "27",
                "defaultLanguage": "bn",
            },
            "status": {
                "privacyStatus": "private",
                "license": "creativeCommon",
                "embeddable": False,
                "publicStatsViewable": False,
                "selfDeclaredMadeForKids": True,
            },
            "contentDetails": {},
        }

        self.channel = {
            "id": "CHANNEL123",
            "snippet": {
                "title": "Curiousee",
            },
        }

    def _mock_youtube_retrieval(self, videos=None):
        """Mock all read-only YouTube retrieval functions."""

        videos = videos or []

        patches = [
            patch.object(
                preschedule,
                "load_publishing_config",
                return_value=self.config,
            ),
            patch.object(
                preschedule,
                "get_my_channel",
                return_value=self.channel,
            ),
            patch.object(
                preschedule,
                "get_uploaded_video_ids",
                return_value=[
                    video["id"] for video in videos
                ],
            ),
            patch.object(
                preschedule,
                "get_video_details",
                return_value=videos,
            ),
        ]

        mocks = [item.start() for item in patches]

        for item in patches:
            self.addCleanup(item.stop)

        return mocks

    def _scheduled_video(self, video_id, publish_at):
        return {
            "id": video_id,
            "snippet": {
                "title": f"Scheduled {video_id}",
            },
            "status": {
                "privacyStatus": "private",
                "publishAt": publish_at,
            },
        }

    def test_custom_output_path(self):
        """An explicit path receives the generated preschedule."""

        self._mock_youtube_retrieval([self.draft_video])

        output_path = self.temp_path / "review" / "preschedule.json"

        result = preschedule.generate_preschedule(output_path)

        self.assertEqual(result, output_path)
        self.assertTrue(output_path.is_file())

        document = json.loads(
            output_path.read_text(encoding="utf-8")
        )

        self.assertEqual(
            document["channel"]["channel_id"],
            "CHANNEL123",
        )
        self.assertEqual(len(document["videos"]), 1)
        self.assertEqual(
            document["videos"][0]["video_id"],
            "VIDEO123",
        )

    def test_default_output_path(self):
        """Without an argument, the standard path is used."""

        default_path = self.temp_path / "preschedule.json"

        self._mock_youtube_retrieval([self.draft_video])

        with patch.object(
            preschedule,
            "PRESCHEDULE_FILE",
            default_path,
        ):
            result = preschedule.generate_preschedule()

        self.assertEqual(result, default_path)
        self.assertTrue(default_path.is_file())

    def test_existing_custom_file_is_not_overwritten(self):
        """An existing custom destination is protected."""

        output_path = self.temp_path / "existing.json"
        original_content = '{"manual_edit": true}'

        output_path.write_text(
            original_content,
            encoding="utf-8",
        )

        with patch.object(
            preschedule,
            "get_my_channel",
        ) as channel_mock:
            with self.assertRaises(FileExistsError):
                preschedule.generate_preschedule(output_path)

        self.assertEqual(
            output_path.read_text(encoding="utf-8"),
            original_content,
        )
        channel_mock.assert_not_called()

    def test_existing_default_file_is_not_overwritten(self):
        """The standard preschedule is also protected."""

        default_path = self.temp_path / "preschedule.json"
        original_content = '{"manual_edit": true}'

        default_path.write_text(
            original_content,
            encoding="utf-8",
        )

        with patch.object(
            preschedule,
            "PRESCHEDULE_FILE",
            default_path,
        ):
            with patch.object(
                preschedule,
                "get_my_channel",
            ) as channel_mock:
                with self.assertRaises(FileExistsError):
                    preschedule.generate_preschedule()

        self.assertEqual(
            default_path.read_text(encoding="utf-8"),
            original_content,
        )
        channel_mock.assert_not_called()

    def test_zero_drafts_generates_empty_preschedule(self):
        """An empty draft queue produces a valid empty video list."""

        self._mock_youtube_retrieval([])

        output_path = self.temp_path / "empty.json"

        result = preschedule.generate_preschedule(output_path)

        document = json.loads(
            result.read_text(encoding="utf-8")
        )

        self.assertEqual(document["videos"], [])
        self.assertEqual(
            document["retrieval_summary"]["drafts_found"],
            0,
        )

    def test_zero_slots_returns_empty_list(self):
        """No slot search is needed when there are no drafts."""

        result = preschedule.find_available_slots(
            0,
            [],
            self.config,
        )

        self.assertEqual(result, [])

    def test_negative_slot_count_is_rejected(self):
        """Negative slot counts are invalid."""

        with self.assertRaises(ValueError):
            preschedule.find_available_slots(
                -1,
                [],
                self.config,
            )

    def test_boolean_slot_count_is_rejected(self):
        """Booleans must not be accepted as integer slot counts."""

        with self.assertRaises(ValueError):
            preschedule.find_available_slots(
                True,
                [],
                self.config,
            )

    def test_first_draft_follows_latest_scheduled_video(self):
        """January 1, 2027 is followed by Monday, January 4."""

        scheduled = [
            self._scheduled_video(
                "SCHEDULED123",
                "2027-01-01T19:00:00+06:00",
            )
        ]

        now = datetime(
            2026, 11, 30, 12, 0,
            tzinfo=self.timezone,
        )

        slots = preschedule.find_available_slots(
            1,
            scheduled,
            self.config,
            now=now,
        )

        self.assertEqual(
            slots,
            [
                datetime(
                    2027, 1, 4, 19, 0,
                    tzinfo=self.timezone,
                )
            ],
        )

    def test_multiple_drafts_receive_consecutive_slots(self):
        """Drafts receive Monday, Wednesday, Friday slots."""

        scheduled = [
            self._scheduled_video(
                "SCHEDULED123",
                "2027-01-01T19:00:00+06:00",
            )
        ]

        now = datetime(
            2026, 11, 30, 12, 0,
            tzinfo=self.timezone,
        )

        slots = preschedule.find_available_slots(
            3,
            scheduled,
            self.config,
            now=now,
        )

        expected = [
            datetime(2027, 1, 4, 19, 0, tzinfo=self.timezone),
            datetime(2027, 1, 6, 19, 0, tzinfo=self.timezone),
            datetime(2027, 1, 8, 19, 0, tzinfo=self.timezone),
        ]

        self.assertEqual(slots, expected)

    def test_latest_scheduled_video_is_used_not_first(self):
        """The latest publication determines the starting boundary."""

        scheduled = [
            self._scheduled_video(
                "OLDER",
                "2026-12-25T19:00:00+06:00",
            ),
            self._scheduled_video(
                "LATEST",
                "2027-01-01T19:00:00+06:00",
            ),
        ]

        now = datetime(
            2026, 11, 30, 12, 0,
            tzinfo=self.timezone,
        )

        slots = preschedule.find_available_slots(
            1,
            scheduled,
            self.config,
            now=now,
        )

        self.assertEqual(
            slots[0],
            datetime(2027, 1, 4, 19, 0, tzinfo=self.timezone),
        )

    def test_later_latest_publication_pushes_draft_forward(self):
        """A later scheduled publication moves the first draft forward."""

        scheduled = [
            self._scheduled_video(
                "LATEST",
                "2027-01-04T20:00:00+06:00",
            )
        ]

        now = datetime(
            2026, 11, 30, 12, 0,
            tzinfo=self.timezone,
        )

        slots = preschedule.find_available_slots(
            1,
            scheduled,
            self.config,
            now=now,
        )

        self.assertEqual(
            slots[0],
            datetime(2027, 1, 6, 19, 0, tzinfo=self.timezone),
        )

    def test_unpublished_private_video_is_not_a_schedule_boundary(self):
        """A private draft without publishAt does not affect scheduling."""

        scheduled = [
            {
                "id": "DRAFT",
                "status": {
                    "privacyStatus": "private",
                },
            }
        ]

        now = datetime(
            2026, 11, 30, 12, 0,
            tzinfo=self.timezone,
        )

        slots = preschedule.find_available_slots(
            1,
            scheduled,
            self.config,
            now=now,
        )

        self.assertEqual(
            slots[0],
            datetime(2026, 11, 30, 19, 0, tzinfo=self.timezone),
        )

    def test_naive_now_is_rejected(self):
        """The reference time must include a timezone."""

        with self.assertRaises(ValueError):
            preschedule.find_available_slots(
                1,
                [],
                self.config,
                now=datetime(2026, 11, 30, 12, 0),
            )

    def test_proposed_defaults_are_applied(self):
        """The proposed entry uses the requested defaults."""

        publish_at = datetime(
            2027, 1, 4, 19, 0,
            tzinfo=self.timezone,
        )

        entry = preschedule.make_video_entry(
            self.draft_video,
            publish_at,
            self.config,
        )

        proposed = entry["proposed"]

        self.assertEqual(
            proposed["metadata"],
            {
                "title": "001 - Test Video",
                "description": "",
                "tags": [],
                "category_id": "22",
                "default_language": "en-US",
            },
        )

        self.assertEqual(
            proposed["settings"],
            {
                "privacy_status": "private",
                "publish_at": "2027-01-04T19:00:00+06:00",
                "license": "youtube",
                "embeddable": True,
                "public_stats_viewable": True,
                "made_for_kids": False,
            },
        )

        self.assertEqual(
            proposed["disclosures"],
            {
                "paid_promotion": False,
                "ai_assistance_used": True,
                "contains_synthetic_media": True,
                "manual_review_required": [
                    "Confirm paid-promotion disclosure in YouTube Studio.",
                    (
                        "Assess whether this video contains realistic "
                        "altered or synthetic content."
                    ),
                ],
            },
        )


if __name__ == "__main__":
    unittest.main()
