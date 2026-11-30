
"""Test YouTube video updates without contacting YouTube."""

import sys
import unittest

from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from curiousee_scheduler.youtube import update_video_resource


class TestYouTubeUpdateResource(unittest.TestCase):

    def setUp(self):
        self.update = {
            "video_id": "TEST_VIDEO_ID_123",
            "parts": ["status"],
            "body": {
                "id": "TEST_VIDEO_ID_123",
                "status": {
                    "privacyStatus": "private",
                    "publishAt": "2027-01-04T19:00:00+06:00",
                },
            },
        }

    @patch("curiousee_scheduler.youtube.get_youtube_service")
    def test_update_request_is_constructed_correctly(
        self,
        mock_get_service,
    ):
        mock_youtube = MagicMock()
        mock_get_service.return_value = mock_youtube

        mock_youtube.videos.return_value.update.return_value.execute.return_value = {
            "id": "TEST_VIDEO_ID_123",
            "status": {
                "privacyStatus": "private",
                "publishAt": "2027-01-04T19:00:00+06:00",
            },
        }

        response = update_video_resource(self.update)

        mock_youtube.videos.return_value.update.assert_called_once_with(
            part="status",
            body=self.update["body"],
        )

        self.assertEqual(
            response["id"],
            "TEST_VIDEO_ID_123",
        )

    @patch("curiousee_scheduler.youtube.get_youtube_service")
    def test_mismatched_video_id_is_rejected(
        self,
        mock_get_service,
    ):
        invalid_update = {
            **self.update,
            "video_id": "DIFFERENT_VIDEO_ID",
        }

        with self.assertRaises(ValueError):
            update_video_resource(invalid_update)

        mock_get_service.assert_not_called()

    @patch("curiousee_scheduler.youtube.get_youtube_service")
    def test_unsupported_part_is_rejected(
        self,
        mock_get_service,
    ):
        invalid_update = {
            **self.update,
            "parts": ["status", "contentDetails"],
        }

        with self.assertRaises(ValueError):
            update_video_resource(invalid_update)

        mock_get_service.assert_not_called()

    @patch("curiousee_scheduler.youtube.get_youtube_service")
    def test_mismatched_parts_and_body_are_rejected(
        self,
        mock_get_service,
    ):
        invalid_update = {
            **self.update,
            "parts": ["snippet"],
        }

        with self.assertRaises(ValueError):
            update_video_resource(invalid_update)

        mock_get_service.assert_not_called()

    @patch("curiousee_scheduler.youtube.get_youtube_service")
    def test_unexpected_response_id_is_rejected(
        self,
        mock_get_service,
    ):
        mock_youtube = MagicMock()
        mock_get_service.return_value = mock_youtube

        mock_youtube.videos.return_value.update.return_value.execute.return_value = {
            "id": "UNEXPECTED_VIDEO_ID",
        }

        with self.assertRaises(RuntimeError):
            update_video_resource(self.update)


if __name__ == "__main__":
    unittest.main(verbosity=2)
