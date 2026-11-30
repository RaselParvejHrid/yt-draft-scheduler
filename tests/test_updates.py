import sys
import unittest

from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


# Make the project's src directory available for imports.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRECTORY = PROJECT_ROOT / "src"

sys.path.insert(0, str(SOURCE_DIRECTORY))

from curiousee_scheduler.updates import build_video_update


TIMEZONE = ZoneInfo("Asia/Dhaka")


def make_test_entry():
    """Create a representative preschedule video entry."""

    future = datetime.now(TIMEZONE) + timedelta(days=7)

    return {
        "video_id": "TEST_VIDEO_ID_123",
        "original_metadata": {
            "snippet": {
                "title": "001 - Original title",
                "description": "Original description",
                "tags": ["Python", "Programming"],
                "categoryId": "27",
                "defaultLanguage": "en",
            },
            "status": {
                "privacyStatus": "private",
                "license": "youtube",
                "embeddable": True,
                "publicStatsViewable": True,
                "selfDeclaredMadeForKids": False,
            },
        },
        "proposed": {
            "metadata": {
                "title": "001 - Original title",
                "description": "Original description",
                "tags": ["Python", "Programming"],
                "category_id": "27",
                "default_language": "en",
            },
            "settings": {
                "privacy_status": "private",
                "publish_at": future.isoformat(),
                "license": "youtube",
                "embeddable": True,
                "public_stats_viewable": True,
                "made_for_kids": False,
            },
            "disclosures": {
                "paid_promotion": False,
                "ai_assistance_used": True,
                "contains_synthetic_media": None,
            },
        },
    }


class TestBuildVideoUpdate(unittest.TestCase):

    def test_unchanged_metadata_does_not_update_snippet(self):
        entry = make_test_entry()

        update = build_video_update(entry, TIMEZONE)

        self.assertEqual(update["parts"], ["status"])
        self.assertNotIn("snippet", update["body"])

    def test_changed_title_includes_complete_snippet(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["title"] = "001 - New title"

        update = build_video_update(entry, TIMEZONE)

        self.assertIn("snippet", update["body"])
        self.assertEqual(
            update["body"]["snippet"]["title"],
            "001 - New title",
        )
        self.assertEqual(
            update["body"]["snippet"]["description"],
            "Original description",
        )

    def test_changed_description_includes_snippet(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["description"] = "New description"

        update = build_video_update(entry, TIMEZONE)

        self.assertIn("snippet", update["body"])

    def test_changed_tags_includes_snippet(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["tags"] = ["Python", "AI"]

        update = build_video_update(entry, TIMEZONE)

        self.assertIn("snippet", update["body"])
        self.assertEqual(
            update["body"]["snippet"]["tags"],
            ["Python", "AI"],
        )

    def test_changed_category_includes_snippet(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["category_id"] = "28"

        update = build_video_update(entry, TIMEZONE)

        self.assertIn("snippet", update["body"])
        self.assertEqual(
            update["body"]["snippet"]["categoryId"],
            "28",
        )

    def test_synthetic_media_true_is_included(self):
        entry = make_test_entry()
        entry["proposed"]["disclosures"][
            "contains_synthetic_media"
        ] = True

        update = build_video_update(entry, TIMEZONE)

        self.assertIs(
            update["body"]["status"]["containsSyntheticMedia"],
            True,
        )

    def test_synthetic_media_false_is_included(self):
        entry = make_test_entry()
        entry["proposed"]["disclosures"][
            "contains_synthetic_media"
        ] = False

        update = build_video_update(entry, TIMEZONE)

        self.assertIs(
            update["body"]["status"]["containsSyntheticMedia"],
            False,
        )

    def test_synthetic_media_null_is_omitted(self):
        entry = make_test_entry()

        update = build_video_update(entry, TIMEZONE)

        self.assertNotIn(
            "containsSyntheticMedia",
            update["body"]["status"],
        )

    def test_past_publication_time_is_rejected(self):
        entry = make_test_entry()

        past = datetime.now(TIMEZONE) - timedelta(days=1)

        entry["proposed"]["settings"]["publish_at"] = past.isoformat()

        with self.assertRaises(ValueError):
            build_video_update(entry, TIMEZONE)

    def test_missing_video_id_is_rejected(self):
        entry = make_test_entry()
        entry["video_id"] = ""

        with self.assertRaises(ValueError):
            build_video_update(entry, TIMEZONE)

    def test_original_metadata_is_not_modified(self):
        entry = make_test_entry()
        original = deepcopy(entry["original_metadata"])

        entry["proposed"]["metadata"]["title"] = "Changed title"

        build_video_update(entry, TIMEZONE)

        self.assertEqual(entry["original_metadata"], original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
