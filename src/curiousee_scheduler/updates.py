
"""Build safe YouTube video update requests without executing them."""

from datetime import datetime
from zoneinfo import ZoneInfo


def _parse_publish_at(
    value: str,
    timezone: ZoneInfo,
) -> datetime:
    """Parse a timezone-aware publication timestamp."""

    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            "A publication timestamp is required."
        )

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except ValueError as error:
        raise ValueError(
            f"Invalid publication timestamp: {value!r}"
        ) from error

    if parsed.tzinfo is None:
        raise ValueError(
            f"Publication time must include a timezone: {value}"
        )

    return parsed.astimezone(timezone)


def _build_snippet(entry: dict) -> tuple[dict, list[str]]:
    """Build a complete writable snippet, preserving omitted values."""

    original_metadata = entry.get("original_metadata")
    proposed = entry.get("proposed")

    if (
        not isinstance(original_metadata, dict)
        or not isinstance(proposed, dict)
    ):
        raise ValueError(
            "Video entry has invalid metadata sections."
        )

    original = original_metadata.get("snippet", {})
    proposed_metadata = proposed.get("metadata", {})

    if (
        not isinstance(original, dict)
        or not isinstance(proposed_metadata, dict)
    ):
        raise ValueError(
            "Video snippet metadata must be objects."
        )

    def chosen(
        field: str,
        original_field: str,
        default,
    ):
        if field in proposed_metadata:
            value = proposed_metadata[field]

            if value is not None or field != "default_language":
                return value

        return original.get(original_field, default)

    snippet = {
        "title": chosen("title", "title", ""),
        "description": chosen("description", "description", ""),
        "tags": chosen("tags", "tags", []),
        "categoryId": chosen("category_id", "categoryId", None),
    }

    default_language = chosen(
        "default_language",
        "defaultLanguage",
        None,
    )

    if default_language is not None:
        snippet["defaultLanguage"] = default_language

    if (
        not isinstance(snippet["title"], str)
        or not snippet["title"].strip()
    ):
        raise ValueError(
            "Video title must be a non-empty string."
        )

    if not isinstance(snippet["description"], str):
        raise ValueError(
            "Video description must be a string."
        )

    if (
        not isinstance(snippet["tags"], list)
        or any(
            not isinstance(tag, str)
            for tag in snippet["tags"]
        )
    ):
        raise ValueError(
            "Video tags must be a list of strings."
        )

    if (
        not isinstance(snippet["categoryId"], str)
        or not snippet["categoryId"].strip()
    ):
        raise ValueError(
            "A valid YouTube category ID is required."
        )

    if default_language is not None and (
        not isinstance(default_language, str)
        or not default_language.strip()
    ):
        raise ValueError(
            "Default language must be a non-empty string when supplied."
        )

    original_values = {
        "title": original.get("title"),
        "description": original.get("description", ""),
        "tags": original.get("tags", []),
        "categoryId": original.get("categoryId"),
    }

    if "defaultLanguage" in snippet:
        original_values["defaultLanguage"] = original.get(
            "defaultLanguage"
        )

    changed = [
        key
        for key, value in snippet.items()
        if value != original_values.get(key)
    ]

    return snippet, changed


def _build_status(
    entry: dict,
    timezone: ZoneInfo,
) -> dict:
    """Build writable status properties while preserving existing settings."""

    original_metadata = entry.get("original_metadata", {})
    proposed = entry.get("proposed", {})

    if (
        not isinstance(original_metadata, dict)
        or not isinstance(proposed, dict)
    ):
        raise ValueError(
            "Video entry has invalid settings sections."
        )

    original = original_metadata.get("status", {})
    settings = proposed.get("settings", {})
    disclosures = proposed.get("disclosures", {})

    if (
        not isinstance(original, dict)
        or not isinstance(settings, dict)
        or not isinstance(disclosures, dict)
    ):
        raise ValueError(
            "Original status, proposed settings, and disclosures "
            "must be objects."
        )

    publish_at = settings.get("publish_at")

    publish_datetime = _parse_publish_at(
        publish_at,
        timezone,
    )

    if publish_datetime <= datetime.now(timezone):
        raise ValueError(
            f"Publication time is not in the future: {publish_at}"
        )

    privacy = settings.get("privacy_status", "private")

    if privacy != "private":
        raise ValueError(
            "Scheduled videos must remain private until publication."
        )

    status = {
        "privacyStatus": "private",
        "publishAt": publish_datetime.isoformat(),
    }

    mapping = {
        "license": "license",
        "embeddable": "embeddable",
        "publicStatsViewable": "public_stats_viewable",
        "selfDeclaredMadeForKids": "made_for_kids",
    }

    for api_field, proposed_field in mapping.items():
        value = settings.get(proposed_field)

        if value is None:
            value = original.get(api_field)

        if value is not None:
            expected_type = (
                bool
                if api_field in {
                    "embeddable",
                    "publicStatsViewable",
                    "selfDeclaredMadeForKids",
                }
                else str
            )

            if not isinstance(value, expected_type):
                raise ValueError(
                    f"{api_field} has an invalid value type."
                )

            status[api_field] = value

    synthetic = disclosures.get("contains_synthetic_media")

    if synthetic is not None:
        if not isinstance(synthetic, bool):
            raise ValueError(
                "contains_synthetic_media must be true, false, or null."
            )

        status["containsSyntheticMedia"] = synthetic

    return status


def build_video_update(
    entry: dict,
    timezone: ZoneInfo,
) -> dict:
    """Build one videos.update request without sending it."""

    video_id = (
        entry.get("video_id")
        if isinstance(entry, dict)
        else None
    )

    if not isinstance(video_id, str) or not video_id.strip():
        raise ValueError(
            "Every video must have a permanent YouTube ID."
        )

    status = _build_status(entry, timezone)
    snippet, changed_fields = _build_snippet(entry)

    body = {
        "id": video_id,
        "status": status,
    }

    parts = ["status"]

    if changed_fields:
        body["snippet"] = snippet
        parts.append("snippet")

    disclosures = entry["proposed"].get("disclosures", {})

    if not isinstance(disclosures, dict):
        raise ValueError(
            f"{video_id}: disclosures must be an object."
        )

    manual_actions = [
        "Verify the paid-promotion disclosure in YouTube Studio."
    ]

    if disclosures.get("contains_synthetic_media") is None:
        manual_actions.append(
            "Assess whether realistic altered or synthetic content "
            "requires YouTube's synthetic-media disclosure."
        )

    return {
        "video_id": video_id,
        "parts": parts,
        "body": body,
        "changed_metadata_fields": changed_fields,
        "manual_actions": manual_actions,
        "ai_assistance_used": disclosures.get(
            "ai_assistance_used"
        ),
    }


def build_update_plan(document: dict) -> list[dict]:
    """Build the complete update plan without modifying YouTube."""

    if not isinstance(document, dict):
        raise ValueError(
            "Preschedule document must be an object."
        )

    schedule = document.get("schedule")
    videos = document.get("videos")

    if (
        not isinstance(schedule, dict)
        or not isinstance(schedule.get("timezone"), str)
    ):
        raise ValueError(
            "Preschedule has no valid schedule timezone."
        )

    if not isinstance(videos, list):
        raise ValueError(
            "Preschedule videos must be a JSON array."
        )

    if not videos:
        retrieval_summary = document.get(
            "retrieval_summary",
            {},
        )

        if (
            not isinstance(retrieval_summary, dict)
            or type(retrieval_summary.get("drafts_found")) is not int
            or retrieval_summary.get("drafts_found") != 0
        ):
            raise ValueError(
                "Preschedule must contain videos unless "
                "retrieval_summary.drafts_found is 0."
            )

        return []

    timezone = ZoneInfo(schedule["timezone"])

    updates = [
        build_video_update(entry, timezone)
        for entry in videos
    ]

    ids = [
        item["video_id"]
        for item in updates
    ]

    if len(ids) != len(set(ids)):
        raise ValueError(
            "Duplicate Video IDs found in the update plan."
        )

    return updates
