
import csv
import os
import tempfile
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT_FILE = (
    PROJECT_ROOT / "data" / "reports" / "scheduling_report.csv"
)

REPORT_COLUMNS = [
    "video_id",
    "original_title",
    "final_title",
    "scheduled_datetime",
    "timezone",
    "paid_promotion",
    "ai_assistance_used",
    "contains_synthetic_media",
    "disclosure_verification",
    "operation_status",
    "error",
]


def _get_nested(
    data: dict,
    *keys: str,
    default: Any = None,
) -> Any:
    """Safely retrieve a value from nested dictionaries."""

    current = data

    for key in keys:
        if not isinstance(current, dict):
            return default

        current = current.get(key)

    return default if current is None else current


def _get_title(value: Any) -> str:
    """Extract a title from a metadata dictionary."""

    if isinstance(value, str):
        return value

    if not isinstance(value, dict):
        return ""

    return str(value.get("title") or "")


def _get_original_title(entry: dict) -> str:
    """Get the video's original YouTube title."""

    original = entry.get("original_metadata", {})

    return _get_title(original.get("snippet", {}))


def _get_final_title(entry: dict) -> str:
    """Get the proposed final title."""

    proposed = entry.get("proposed", {})

    metadata = proposed.get("metadata", {})
    title = _get_title(metadata)

    if title:
        return title

    return _get_title(proposed.get("title", ""))


def _get_proposed_settings(entry: dict) -> dict:
    """Get the proposed video settings."""

    proposed = entry.get("proposed", {})

    settings = proposed.get("settings", {})

    return settings if isinstance(settings, dict) else {}


def _get_disclosures(entry: dict) -> dict:
    """Get the proposed disclosure values."""

    proposed = entry.get("proposed", {})

    disclosures = proposed.get("disclosures", {})

    return disclosures if isinstance(disclosures, dict) else {}


def _format_value(value: Any) -> str:
    """Convert values into readable CSV text."""

    if value is None:
        return "Not specified"

    if isinstance(value, bool):
        return "Yes" if value else "No"

    return str(value)


def _get_scheduled_datetime(entry: dict) -> str:
    """Extract the proposed publication timestamp."""

    settings = _get_proposed_settings(entry)

    value = settings.get("publish_at")

    if value is None:
        value = settings.get("publishAt")

    if value is None:
        value = entry.get("publish_at")

    return str(value) if value is not None else ""


def _get_result_map(execution_result: dict) -> dict[str, dict]:
    """Index execution results by permanent YouTube Video ID."""

    results = execution_result.get("results", [])

    if not isinstance(results, list):
        raise ValueError(
            "Execution results must be provided as a list."
        )

    result_map = {}

    for item in results:
        if not isinstance(item, dict):
            continue

        video_id = item.get("video_id")

        if not isinstance(video_id, str) or not video_id:
            continue

        result_map[video_id] = item

    return result_map


def _disclosure_verification(
    entry: dict,
    operation_status: str,
) -> str:
    """
    Describe which disclosure items were verified
    and which still require manual attention.
    """

    disclosures = _get_disclosures(entry)

    paid_promotion = disclosures.get("paid_promotion")
    ai_assistance = disclosures.get("ai_assistance_used")
    synthetic_media = disclosures.get("contains_synthetic_media")

    notes = []

    # Paid promotion is not writable through the documented
    # YouTube Data API videos.update resource.
    notes.append("Paid promotion requires manual verification")

    # AI assistance is an internal planning declaration.
    # It is not a writable YouTube Data API property.
    if ai_assistance is not None:
        notes.append("AI assistance is user-declared, not API-verifiable")

    if synthetic_media is None:
        notes.append("Synthetic media disclosure requires manual review")

    elif operation_status in {
        "succeeded",
        "already_scheduled",
    }:
        notes.append("Synthetic media setting submitted and verified")

    else:
        notes.append("Synthetic media setting not verified")

    if paid_promotion is None:
        notes.append("Paid promotion value not specified")

    return "; ".join(notes)


def _build_report_row(
    entry: dict,
    result: dict | None,
    timezone: str,
) -> dict:
    """Build one CSV row for a video."""

    video_id = entry.get("video_id", "")

    result = result or {}

    operation_status = result.get(
        "status",
        "not_attempted",
    )

    disclosures = _get_disclosures(entry)

    error = result.get("error", "")

    if not error and operation_status in {
        "failed",
        "manual_action_required",
    }:
        error = result.get("message", "")

    return {
        "video_id": video_id,
        "original_title": _get_original_title(entry),
        "final_title": _get_final_title(entry),
        "scheduled_datetime": _get_scheduled_datetime(entry),
        "timezone": timezone,
        "paid_promotion": _format_value(
            disclosures.get("paid_promotion")
        ),
        "ai_assistance_used": _format_value(
            disclosures.get("ai_assistance_used")
        ),
        "contains_synthetic_media": _format_value(
            disclosures.get("contains_synthetic_media")
        ),
        "disclosure_verification": _disclosure_verification(
            entry,
            operation_status,
        ),
        "operation_status": operation_status,
        "error": str(error or ""),
    }


def write_scheduling_report(
    plan: dict,
    execution_result: dict,
    output_path: str | Path | None = None,
) -> Path:
    """
    Generate the scheduling CSV report.

    The report is written atomically so an interrupted write
    does not leave a partially written report.
    """

    if not isinstance(plan, dict):
        raise ValueError("The scheduling plan must be a dictionary.")

    if not isinstance(execution_result, dict):
        raise ValueError(
            "The execution result must be a dictionary."
        )

    document = plan.get("document")

    if not isinstance(document, dict):
        raise ValueError(
            "The scheduling plan does not contain a valid document."
        )

    videos = document.get("videos")

    if not isinstance(videos, list):
        raise ValueError(
            "The preschedule does not contain a valid videos list."
        )

    schedule = document.get("schedule", {})

    timezone = (
        schedule.get("timezone", "Asia/Dhaka")
        if isinstance(schedule, dict)
        else "Asia/Dhaka"
    )

    result_map = _get_result_map(execution_result)

    rows = []

    for entry in videos:
        if not isinstance(entry, dict):
            continue

        video_id = entry.get("video_id", "")

        result = result_map.get(video_id)

        rows.append(
            _build_report_row(
                entry,
                result,
                timezone,
            )
        )

    destination = (
        DEFAULT_REPORT_FILE
        if output_path is None
        else Path(output_path)
    )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            suffix=".tmp",
            prefix="scheduling_report_",
            dir=destination.parent,
            delete=False,
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            writer = csv.DictWriter(
                temporary_file,
                fieldnames=REPORT_COLUMNS,
                extrasaction="ignore",
            )

            writer.writeheader()
            writer.writerows(rows)

        os.replace(
            temporary_path,
            destination,
        )

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    return destination
