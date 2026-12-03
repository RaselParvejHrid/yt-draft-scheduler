
"""Validate preschedule documents and compare them with live YouTube data.

All functions in this module are read-only with respect to YouTube.
"""

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from curiousee_scheduler.drafts import get_title_sequence
from curiousee_scheduler.youtube import (
    get_my_channel,
    get_uploaded_video_ids,
    get_video_details,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRESCHEDULE_FILE = PROJECT_ROOT / "data" / "preschedule.json"
CONFIG_FILE = PROJECT_ROOT / "config" / "publishing.json"

ALLOWED_PRIVACY_STATUSES = {"private", "unlisted", "public"}
ALLOWED_LICENSES = {"youtube", "creativeCommon"}
ALLOWED_JOURNAL_STATES = {
    "pending",
    "in_progress",
    "succeeded",
    "already_scheduled",
    "failed",
    "manual_action_required",
}


def load_preschedule(
    path: str | Path | None = None,
) -> dict:
    """Load an editable preschedule without changing it.

    If no path is provided, load the standard preschedule file.
    """

    source = PRESCHEDULE_FILE if path is None else Path(path)

    if not source.exists():
        raise FileNotFoundError(
            f"Preschedule file not found: {source}"
        )

    try:
        with source.open("r", encoding="utf-8") as file:
            document = json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Preschedule contains invalid JSON: {error}"
        ) from error

    if not isinstance(document, dict):
        raise ValueError(
            "The preschedule root must be a JSON object."
        )

    return document


def _load_config() -> dict:
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"Publishing configuration not found: {CONFIG_FILE}"
        )

    with CONFIG_FILE.open("r", encoding="utf-8") as file:
        config = json.load(file)

    if not isinstance(config, dict):
        raise ValueError(
            "Publishing configuration must be a JSON object."
        )

    return config


def _parse_datetime(
    value: str,
    timezone_name: str,
) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            "Publication time must be a non-empty string."
        )

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except ValueError as error:
        raise ValueError(
            f"Invalid publication datetime: {value}"
        ) from error

    if parsed.tzinfo is None:
        raise ValueError(
            "Publication datetime must include a timezone offset."
        )

    try:
        target = ZoneInfo(timezone_name)

    except (ZoneInfoNotFoundError, TypeError) as error:
        raise ValueError(
            f"Unknown timezone: {timezone_name}"
        ) from error

    return parsed.astimezone(target)


def _normalize_metadata(snippet: dict) -> dict:
    if not isinstance(snippet, dict):
        raise ValueError(
            "YouTube snippet must be an object."
        )

    return {
        "title": snippet.get("title", ""),
        "description": snippet.get("description", ""),
        "tags": snippet.get("tags", []),
        "categoryId": snippet.get("categoryId", ""),
        "defaultLanguage": snippet.get("defaultLanguage"),
    }


def _metadata_differences(
    current: dict,
    expected: dict,
) -> list[str]:
    current_values = _normalize_metadata(current)

    return [
        field
        for field, expected_value in expected.items()
        if current_values.get(field) != expected_value
    ]


def _metadata_matches(
    current: dict,
    expected: dict,
) -> bool:
    return not _metadata_differences(current, expected)


def _get_expected_metadata(
    entry: dict,
) -> tuple[dict, dict]:
    original = entry.get("original_metadata", {})
    proposed = entry.get("proposed", {})

    original_snippet = (
        original.get("snippet", {})
        if isinstance(original, dict)
        else {}
    )

    proposed_metadata = (
        proposed.get("metadata", {})
        if isinstance(proposed, dict)
        else {}
    )

    if not isinstance(original_snippet, dict):
        original_snippet = {}

    if not isinstance(proposed_metadata, dict):
        proposed_metadata = {}

    original_values = _normalize_metadata(original_snippet)
    proposed_values = original_values.copy()

    mapping = {
        "title": "title",
        "description": "description",
        "tags": "tags",
        "category_id": "categoryId",
        "default_language": "defaultLanguage",
    }

    for source, target in mapping.items():
        if source in proposed_metadata:
            proposed_values[target] = proposed_metadata[source]

    return original_values, proposed_values


def _get_journal_entries(
    journal: dict | None,
) -> dict:
    if journal is None:
        return {}

    if not isinstance(journal, dict):
        raise ValueError(
            "Execution journal must be an object."
        )

    entries = journal.get("videos", {})

    if isinstance(entries, dict):
        return entries

    if isinstance(entries, list):
        result = {}

        for entry in entries:
            if (
                isinstance(entry, dict)
                and isinstance(entry.get("video_id"), str)
            ):
                result[entry["video_id"]] = entry

        return result

    raise ValueError(
        "Execution journal videos must be an object or array."
    )


def validate_structure(
    document: dict,
    journal: dict | None = None,
) -> dict:
    """Validate JSON shape and values without YouTube API requests."""

    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(document, dict):
        return {
            "valid": False,
            "errors": ["Preschedule must be a JSON object."],
            "warnings": [],
        }

    # Validate channel information.

    channel = document.get("channel")

    if not isinstance(channel, dict):
        errors.append(
            "The channel section is missing or invalid."
        )
        channel = {}

    channel_id = channel.get("channel_id")

    if not isinstance(channel_id, str) or not channel_id.strip():
        errors.append(
            "A valid channel.channel_id is required."
        )

    # Validate publishing schedule.

    schedule = document.get("schedule")

    if not isinstance(schedule, dict):
        errors.append(
            "The schedule section is missing or invalid."
        )
        schedule = {}

    timezone_name = schedule.get("timezone")
    timezone_valid = False

    if not isinstance(timezone_name, str) or not timezone_name.strip():
        errors.append(
            "A valid schedule.timezone is required."
        )
        timezone_name = ""

    else:
        try:
            ZoneInfo(timezone_name)
            timezone_valid = True

        except (ZoneInfoNotFoundError, TypeError):
            errors.append(
                f"Unknown scheduling timezone: {timezone_name}"
            )

    days = schedule.get("publishing_days")

    if (
        not isinstance(days, list)
        or not days
        or any(
            type(day) is not int or day not in range(7)
            for day in days
        )
    ):
        errors.append(
            "schedule.publishing_days must be a non-empty "
            "list of weekday numbers from 0 to 6."
        )
        days = []

    elif len(days) != len(set(days)):
        errors.append(
            "schedule.publishing_days contains duplicates."
        )

    publishing_time = schedule.get("publishing_time")

    if (
        not isinstance(publishing_time, str)
        or not re.fullmatch(
            r"(?:[01]\d|2[0-3]):[0-5]\d",
            publishing_time,
        )
    ):
        errors.append(
            "schedule.publishing_time must use HH:MM format."
        )
        publishing_time = ""

    # Validate video entries.
    #
    # An empty list is allowed only when the retrieval summary
    # explicitly confirms that no drafts were found.

    videos = document.get("videos")

    if not isinstance(videos, list):
        errors.append(
            "The videos section must be a JSON array."
        )
        videos = []

    elif not videos:
        retrieval_summary = document.get(
            "retrieval_summary",
            {},
        )

        if (
            not isinstance(retrieval_summary, dict)
            or type(retrieval_summary.get("drafts_found")) is not int
            or retrieval_summary.get("drafts_found") != 0
        ):
            errors.append(
                "An empty videos array is allowed only when "
                "retrieval_summary.drafts_found is 0."
            )

    video_ids: list[str] = []
    slots: list[str] = []
    publication_dates: list[str] = []
    sequence_numbers: list[int] = []

    try:
        journal_entries = _get_journal_entries(journal)

    except (TypeError, ValueError) as error:
        errors.append(
            f"Invalid execution journal: {error}"
        )
        journal_entries = {}

    for index, entry in enumerate(videos):
        prefix = f"Video entry {index + 1}"

        if not isinstance(entry, dict):
            errors.append(
                f"{prefix} must be a JSON object."
            )
            continue

        video_id = entry.get("video_id")

        if not isinstance(video_id, str) or not video_id.strip():
            errors.append(
                f"{prefix}: video_id is missing or invalid."
            )
            continue

        video_ids.append(video_id)

        original = entry.get("original_metadata")
        proposed = entry.get("proposed")

        if not isinstance(original, dict):
            errors.append(
                f"{video_id}: original_metadata must be an object."
            )
            original = {}

        if not isinstance(proposed, dict):
            errors.append(
                f"{video_id}: proposed must be an object."
            )
            proposed = {}

        original_snippet = original.get("snippet", {})
        metadata = proposed.get("metadata", {})

        if not isinstance(original_snippet, dict):
            errors.append(
                f"{video_id}: original_metadata.snippet is invalid."
            )
            original_snippet = {}

        if not isinstance(metadata, dict):
            errors.append(
                f"{video_id}: proposed.metadata must be an object."
            )
            metadata = {}

        # Validate editable metadata.

        for field in ("title", "category_id"):
            value = metadata.get(field)

            if not isinstance(value, str) or not value.strip():
                errors.append(
                    f"{video_id}: proposed metadata field "
                    f"{field} must be a non-empty string."
                )

        if not isinstance(metadata.get("description"), str):
            errors.append(
                f"{video_id}: proposed description must be a string."
            )

        tags = metadata.get("tags", [])

        if (
            not isinstance(tags, list)
            or any(not isinstance(tag, str) for tag in tags)
        ):
            errors.append(
                f"{video_id}: proposed tags must be a list of strings."
            )

        language = metadata.get("default_language")

        if language is not None and (
            not isinstance(language, str) or not language.strip()
        ):
            errors.append(
                f"{video_id}: default_language must be "
                "a non-empty string or null."
            )

        # Validate video settings.

        settings = proposed.get("settings", {})

        if not isinstance(settings, dict):
            errors.append(
                f"{video_id}: proposed.settings must be an object."
            )
            settings = {}

        privacy = settings.get("privacy_status", "private")

        if (
            not isinstance(privacy, str)
            or privacy not in ALLOWED_PRIVACY_STATUSES
        ):
            errors.append(
                f"{video_id}: unsupported privacy status {privacy!r}."
            )

        elif privacy != "private":
            errors.append(
                f"{video_id}: scheduled videos must remain private "
                "until their scheduled publication time."
            )

        license_value = settings.get("license", "youtube")

        if (
            not isinstance(license_value, str)
            or license_value not in ALLOWED_LICENSES
        ):
            errors.append(
                f"{video_id}: unsupported license {license_value!r}."
            )

        for field in (
            "embeddable",
            "public_stats_viewable",
            "made_for_kids",
        ):
            value = settings.get(field)

            if value is not None and not isinstance(value, bool):
                errors.append(
                    f"{video_id}: settings.{field} must be a boolean."
                )

        # Validate publication time.

        publish_at = settings.get("publish_at")

        if not isinstance(publish_at, str) or not publish_at.strip():
            errors.append(
                f"{video_id}: proposed.settings.publish_at "
                "is missing or invalid."
            )

        elif timezone_valid:
            try:
                local_time = _parse_datetime(
                    publish_at,
                    timezone_name,
                )

                if local_time <= datetime.now(
                    ZoneInfo(timezone_name)
                ):
                    errors.append(
                        f"{video_id}: proposed publication time "
                        "must be in the future."
                    )

                if days and local_time.weekday() not in days:
                    errors.append(
                        f"{video_id}: publication weekday "
                        f"{local_time.strftime('%A')} is not an "
                        "allowed publishing day."
                    )

                if (
                    publishing_time
                    and local_time.strftime("%H:%M") != publishing_time
                ):
                    errors.append(
                        f"{video_id}: publication time "
                        f"{local_time.strftime('%H:%M')} does not "
                        f"match configured time {publishing_time}."
                    )

                slots.append(local_time.isoformat())
                publication_dates.append(local_time.date().isoformat())

            except ValueError as error:
                errors.append(
                    f"{video_id}: {error}"
                )

        # Check title sequence numbers.

        proposed_title = metadata.get("title", "")

        if isinstance(proposed_title, str):
            sequence = get_title_sequence(proposed_title)

            if sequence is not None:
                sequence_numbers.append(sequence)

        # Validate disclosure settings.

        disclosures = proposed.get("disclosures", {})

        if not isinstance(disclosures, dict):
            errors.append(
                f"{video_id}: proposed.disclosures must be an object."
            )
            disclosures = {}

        for field in (
            "paid_promotion",
            "ai_assistance_used",
            "contains_synthetic_media",
        ):
            value = disclosures.get(field)

            if value is not None and not isinstance(value, bool):
                errors.append(
                    f"{video_id}: disclosures.{field} "
                    "must be true, false, or null."
                )

        if disclosures.get("paid_promotion") is not None:
            warnings.append(
                f"{video_id}: paid-promotion disclosure must be "
                "checked manually in YouTube Studio; the API "
                "cannot write this setting."
            )

        if disclosures.get("contains_synthetic_media") is None:
            warnings.append(
                f"{video_id}: synthetic-media disclosure has not "
                "been assessed; determine whether YouTube disclosure "
                "is required."
            )

        # Check execution journal state.

        journal_entry = journal_entries.get(video_id)

        if journal_entry is not None:
            if not isinstance(journal_entry, dict):
                errors.append(
                    f"{video_id}: journal entry must be an object."
                )

            else:
                journal_status = journal_entry.get("status")

                if journal_status not in ALLOWED_JOURNAL_STATES:
                    errors.append(
                        f"{video_id}: journal contains an invalid status."
                    )

    # Detect duplicate Video IDs.

    for video_id, count in Counter(video_ids).items():
        if count > 1:
            errors.append(
                f"Duplicate Video ID in preschedule: {video_id}."
            )

    # Detect duplicate publication slots.
    # The stricter rule is one video per local calendar date, even if
    # two proposed timestamps on that date have different clock times.

    for slot, count in Counter(slots).items():
        if count > 1:
            errors.append(
                f"Multiple videos are assigned to the same slot: {slot}."
            )

    for publication_date, count in Counter(publication_dates).items():
        if count > 1:
            errors.append(
                "Only one video may be scheduled per calendar date. "
                f"Duplicate publication date: {publication_date}."
            )

    # Duplicate sequence numbers are warnings, not errors.

    for sequence, count in Counter(sequence_numbers).items():
        if count > 1:
            warnings.append(
                f"Duplicate video title sequence number: {sequence}."
            )

    # The journal must describe exactly the same Video IDs.

    if journal is not None:
        try:
            journal_ids = set(journal_entries)
            document_ids = set(video_ids)

            if journal_ids != document_ids:
                errors.append(
                    "The execution journal's Video IDs do not "
                    "exactly match the preschedule."
                )

        except Exception:
            errors.append(
                "The execution journal structure is invalid."
            )

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }


def validate_against_youtube(
    document: dict,
    journal: dict | None = None,
) -> dict:
    """Compare the preschedule with current YouTube data.

    This function never modifies videos.
    """

    errors: list[str] = []
    warnings: list[str] = []

    channel = document.get("channel", {})

    expected_channel_id = (
        channel.get("channel_id")
        if isinstance(channel, dict)
        else None
    )

    current_channel = get_my_channel()

    if (
        not isinstance(current_channel, dict)
        or current_channel.get("id") != expected_channel_id
    ):
        return {
            "valid": False,
            "errors": [
                "The authorized Google account is connected to a "
                "different YouTube channel than the preschedule."
            ],
            "warnings": [],
        }

    videos = document.get("videos", [])

    # If no drafts were found, channel identity is sufficient for
    # this read-only check. There are no proposed slots or Video IDs
    # to compare, so retrieving every uploaded video is unnecessary.

    if not videos:
        return {
            "valid": True,
            "errors": [],
            "warnings": [
                "No draft videos were found. Channel identity was "
                "verified; no video-level checks were necessary."
            ],
        }

    requested_ids = [
        entry["video_id"]
        for entry in videos
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("video_id"), str)
        )
    ]

    uploaded_ids = set(get_uploaded_video_ids())

    missing_from_uploads = set(requested_ids) - uploaded_ids

    for video_id in sorted(missing_from_uploads):
        errors.append(
            f"{video_id}: Video ID is not present in the "
            "channel's uploads playlist."
        )

    current_videos = get_video_details(requested_ids)

    current_by_id = {
        video.get("id"): video
        for video in current_videos
        if isinstance(video, dict) and video.get("id")
    }

    other_ids = uploaded_ids - set(requested_ids)

    other_videos = (
        get_video_details(sorted(other_ids))
        if other_ids
        else []
    )

    timezone_name = document["schedule"]["timezone"]
    occupied_dates: set[str] = set()

    for video in other_videos:
        status = (
            video.get("status", {})
            if isinstance(video, dict)
            else {}
        )

        publish_at = (
            status.get("publishAt")
            if isinstance(status, dict)
            else None
        )

        if publish_at:
            try:
                occupied_dates.add(
                    _parse_datetime(
                        publish_at,
                        timezone_name,
                    ).date().isoformat()
                )

            except ValueError:
                warnings.append(
                    "An existing scheduled video has an invalid "
                    "publication timestamp."
                )

    journal_entries = _get_journal_entries(journal)

    for entry in videos:
        if not isinstance(entry, dict) or not entry.get("video_id"):
            continue

        video_id = entry["video_id"]
        current = current_by_id.get(video_id)

        if current is None:
            errors.append(
                f"{video_id}: video was not returned by YouTube; "
                "it may be deleted or inaccessible."
            )
            continue

        status = current.get("status", {})
        snippet = current.get("snippet", {})

        if (
            not isinstance(status, dict)
            or not isinstance(snippet, dict)
        ):
            errors.append(
                f"{video_id}: YouTube returned an invalid video resource."
            )
            continue

        privacy = status.get("privacyStatus")
        actual_publish = status.get("publishAt")

        journal_entry = journal_entries.get(video_id)

        journal_status = (
            journal_entry.get("status")
            if isinstance(journal_entry, dict)
            else None
        )

        proposed = entry.get("proposed", {})

        settings = (
            proposed.get("settings", {})
            if isinstance(proposed, dict)
            else {}
        )

        intended = (
            settings.get("publish_at")
            if isinstance(settings, dict)
            else None
        )

        already_applied = False

        if privacy == "private" and actual_publish and intended:
            try:
                already_applied = (
                    _parse_datetime(
                        actual_publish,
                        timezone_name,
                    )
                    == _parse_datetime(
                        intended,
                        timezone_name,
                    )
                )

            except ValueError:
                pass

        recoverable_states = {
            "in_progress",
            "failed",
            "manual_action_required",
            "succeeded",
            "already_scheduled",
        }

        if privacy != "private" or actual_publish:
            if not (
                already_applied
                and journal_status in recoverable_states
            ):
                errors.append(
                    f"{video_id}: video is no longer an eligible "
                    f"private draft. Current privacy status: "
                    f"{privacy!r}; publishAt: {actual_publish!r}."
                )

        original_values, proposed_values = (
            _get_expected_metadata(entry)
        )

        original_differences = _metadata_differences(
            snippet,
            original_values,
        )

        matches_proposed = _metadata_matches(
            snippet,
            proposed_values,
        )

        if original_differences and not matches_proposed:
            errors.append(
                f"{video_id}: YouTube metadata has changed since "
                "preschedule generation. Changed fields: "
                f"{', '.join(original_differences)}."
            )

        if intended:
            try:
                proposed_date = _parse_datetime(
                    intended,
                    timezone_name,
                ).date().isoformat()

                if proposed_date in occupied_dates:
                    errors.append(
                        f"{video_id}: proposed publication date "
                        "is already occupied by another scheduled video. "
                        "Only one video may be scheduled per calendar date."
                    )

            except ValueError:
                # Structural validation already reports malformed
                # timestamps.
                pass

        if journal_status in {
            "succeeded",
            "already_scheduled",
        }:
            warnings.append(
                f"{video_id}: journal indicates this video was "
                f"previously processed ({journal_status})."
            )

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }


def validate_preschedule(
    journal: dict | None = None,
    preschedule_path: str | Path | None = None,
) -> dict:
    """Run structural and read-only live validation.

    `preschedule_path` selects the exact JSON file to validate.
    If omitted, the standard preschedule path is used.
    """

    source = (
        PRESCHEDULE_FILE
        if preschedule_path is None
        else Path(preschedule_path)
    )

    print("Validating preschedule...")
    print(f"File: {source}")
    print("This operation is read-only.\n")

    try:
        document = load_preschedule(source)

    except (FileNotFoundError, ValueError, OSError) as error:
        return {
            "valid": False,
            "errors": [str(error)],
            "warnings": [],
        }

    structure = validate_structure(
        document,
        journal=journal,
    )

    errors = list(structure["errors"])
    warnings = list(structure["warnings"])

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "warnings": warnings,
        }

    try:
        live = validate_against_youtube(
            document,
            journal=journal,
        )

        errors.extend(live["errors"])
        warnings.extend(live["warnings"])

    except Exception as error:
        errors.append(
            "Unable to complete live YouTube validation: "
            f"{type(error).__name__}: {error}"
        )

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }
