
"""Unit tests for preschedule validation helpers."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRECTORY = PROJECT_ROOT / "src"

sys.path.insert(0, str(SOURCE_DIRECTORY))

from curiousee_scheduler.validation import (
    _get_expected_metadata,
    validate_structure,
)


def make_test_entry():
    return {
        "original_metadata": {
            "snippet": {
                "title": "001 - Original title",
                "description": "Original description",
                "tags": ["Python", "Programming"],
                "categoryId": "27",
                "defaultLanguage": "en",
            }
        },
        "proposed": {
            "metadata": {
                "title": "001 - Original title",
                "description": "Original description",
                "tags": ["Python", "Programming"],
                "category_id": "27",
                "default_language": "en",
            }
        },
    }


class TestExpectedMetadata(unittest.TestCase):

    def test_unchanged_metadata_matches_original(self):
        entry = make_test_entry()

        original, proposed = _get_expected_metadata(entry)

        self.assertEqual(original, proposed)

    def test_missing_proposed_fields_preserve_original_values(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"] = {}

        original, proposed = _get_expected_metadata(entry)

        self.assertEqual(original, proposed)

    def test_changed_title_preserves_other_original_fields(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["title"] = "001 - New title"

        original, proposed = _get_expected_metadata(entry)

        self.assertEqual(proposed["title"], "001 - New title")
        self.assertEqual(
            proposed["description"],
            original["description"],
        )
        self.assertEqual(proposed["tags"], original["tags"])
        self.assertEqual(
            proposed["categoryId"],
            original["categoryId"],
        )

    def test_changed_description_preserves_other_original_fields(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["description"] = "New description"

        original, proposed = _get_expected_metadata(entry)

        self.assertEqual(proposed["description"], "New description")
        self.assertEqual(proposed["title"], original["title"])
        self.assertEqual(proposed["tags"], original["tags"])

    def test_explicit_null_is_not_replaced_by_original_value(self):
        entry = make_test_entry()
        entry["proposed"]["metadata"]["description"] = None

        original, proposed = _get_expected_metadata(entry)

        self.assertIsNone(proposed["description"])
        self.assertEqual(
            original["description"],
            "Original description",
        )

    def test_original_metadata_is_not_modified(self):
        entry = make_test_entry()
        original_copy = deepcopy(entry["original_metadata"])

        _get_expected_metadata(entry)

        self.assertEqual(entry["original_metadata"], original_copy)


if __name__ == "__main__":
    unittest.main(verbosity=2)
