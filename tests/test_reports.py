
import csv
import tempfile
import unittest
from pathlib import Path

from curiousee_scheduler.reports import (
    REPORT_COLUMNS,
    write_scheduling_report,
)


class TestSchedulingReports(unittest.TestCase):

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()

        self.output_path = (
            Path(self.temporary_directory.name)
            / "scheduling_report.csv"
        )

        self.plan = {
            "document": {
                "schedule": {
                    "timezone": "Asia/Dhaka",
                },
                "videos": [
                    {
                        "video_id": "VIDEO_001",
                        "original_metadata": {
                            "snippet": {
                                "title": "Original title",
                            },
                        },
                        "proposed": {
                            "metadata": {
                                "title": "Updated title",
                            },
                            "settings": {
                                "publish_at": "2026-12-02T19:00:00+06:00",
                            },
                            "disclosures": {
                                "paid_promotion": False,
                                "ai_assistance_used": True,
                                "contains_synthetic_media": False,
                            },
                        },
                    },
                ],
            },
        }

        self.execution_result = {
            "results": [
                {
                    "video_id": "VIDEO_001",
                    "status": "succeeded",
                    "message": "Video scheduled and verified.",
                },
            ],
        }

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_report_is_created(self):
        path = write_scheduling_report(
            self.plan,
            self.execution_result,
            self.output_path,
        )

        self.assertTrue(path.exists())

    def test_report_contains_expected_columns(self):
        write_scheduling_report(
            self.plan,
            self.execution_result,
            self.output_path,
        )

        with self.output_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            reader = csv.DictReader(file)

            self.assertEqual(
                reader.fieldnames,
                REPORT_COLUMNS,
            )

    def test_video_information_is_recorded(self):
        write_scheduling_report(
            self.plan,
            self.execution_result,
            self.output_path,
        )

        with self.output_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            rows = list(csv.DictReader(file))

        self.assertEqual(len(rows), 1)

        row = rows[0]

        self.assertEqual(row["video_id"], "VIDEO_001")
        self.assertEqual(row["original_title"], "Original title")
        self.assertEqual(row["final_title"], "Updated title")
        self.assertEqual(row["timezone"], "Asia/Dhaka")
        self.assertEqual(row["operation_status"], "succeeded")

    def test_paid_promotion_requires_manual_verification(self):
        write_scheduling_report(
            self.plan,
            self.execution_result,
            self.output_path,
        )

        with self.output_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            row = next(csv.DictReader(file))

        self.assertIn(
            "Paid promotion requires manual verification",
            row["disclosure_verification"],
        )

    def test_missing_execution_result_is_not_reported_as_success(self):
        write_scheduling_report(
            self.plan,
            {"results": []},
            self.output_path,
        )

        with self.output_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            row = next(csv.DictReader(file))

        self.assertEqual(
            row["operation_status"],
            "not_attempted",
        )

    def test_empty_video_list_creates_header_only_report(self):
        self.plan["document"]["videos"] = []

        write_scheduling_report(
            self.plan,
            {"results": []},
            self.output_path,
        )

        with self.output_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as file:
            reader = csv.DictReader(file)

            self.assertEqual(reader.fieldnames, REPORT_COLUMNS)
            self.assertEqual(list(reader), [])

    def test_invalid_plan_is_rejected(self):
        with self.assertRaises(ValueError):
            write_scheduling_report(
                {},
                self.execution_result,
                self.output_path,
            )


if __name__ == "__main__":
    unittest.main()
