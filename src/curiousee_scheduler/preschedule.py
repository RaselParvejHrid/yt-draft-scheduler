
"""Build a read-only, editable YouTube preschedule file."""

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from curiousee_scheduler.drafts import (
    find_duplicate_sequence_numbers,
    get_title_sequence,
    is_draft_video,
    sort_draft_videos,
)
from curiousee_scheduler.youtube import (
    get_my_channel,
    get_uploaded_video_ids,
    get_video_details,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = PROJECT_ROOT / "config" / "publishing.json"
PRESCHEDULE_FILE = PROJECT_ROOT / "data" / "preschedule.json"


def load_publishing_config() -> dict:
    """Load and validate the publishing configuration."""

    if not CONFIG_FILE.is_file():
        raise FileNotFoundError(
            f"Publishing configuration not found: {CONFIG_FILE}"
        )

    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    if not isinstance(config, dict):
        raise ValueError("Publishing configuration must be a JSON object.")

    try:
        timezone = ZoneInfo(config["timezone"])
        days = config["publishing_days"]
        publish_time = time.fromisoformat(config["publishing_time"])
        schedule_after = config["schedule_after"]
    except KeyError as error:
        raise ValueError(
            f"Missing publishing configuration field: {error.args[0]}"
        ) from error
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Invalid publishing configuration: {error}"
        ) from error

    if not isinstance(days, list) or not days:
        raise ValueError("publishing_days must be a non-empty list.")

    if any(
        type(day) is not int or day < 0 or day > 6
        for day in days
    ):
        raise ValueError("Publishing days must be integers from 0 to 6.")

    if len(days) != len(set(days)):
        raise ValueError("Publishing days must not contain duplicates.")

    if publish_time.second or publish_time.microsecond:
        raise ValueError("Publishing time must use minute precision.")

    # schedule_after is required as a configuration key, but its value
    # may be null to preserve the original automatic scheduling behavior.
    schedule_after_date = None

    if schedule_after is not None:
        if not isinstance(schedule_after, str):
            raise ValueError(
                "schedule_after must be null or a date in YYYY-MM-DD format."
            )

        try:
            schedule_after_date = date.fromisoformat(schedule_after)
        except ValueError as error:
            raise ValueError(
                "schedule_after must use YYYY-MM-DD format."
            ) from error

        if schedule_after_date.isoformat() != schedule_after:
            raise ValueError(
                "schedule_after must use YYYY-MM-DD format."
            )

    disclosures = config.get("default_disclosures")

    if not isinstance(disclosures, dict):
        raise ValueError("default_disclosures must be a JSON object.")

    for field in (
        "paid_promotion",
        "ai_assistance_used",
        "contains_synthetic_media",
    ):
        if type(disclosures.get(field)) is not bool:
            raise ValueError(
                f"default_disclosures.{field} must be true or false."
            )

    return {
        **config,
        "_timezone_object": timezone,
        "_time_object": publish_time,
        "_schedule_after_date": schedule_after_date,
    }


def parse_youtube_datetime(value: str, timezone: ZoneInfo) -> datetime:
    """Parse a YouTube RFC 3339 timestamp and convert it to local time."""

    if not isinstance(value, str) or not value.strip():
        raise ValueError("YouTube timestamp must be a non-empty string.")

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError as error:
        raise ValueError(
            f"Invalid YouTube timestamp: {value}"
        ) from error

    if parsed.tzinfo is None:
        raise ValueError(f"Timestamp has no timezone: {value}")

    return parsed.astimezone(timezone)


def find_available_slots(
    number_of_slots: int,
    scheduled_videos: list[dict],
    config: dict,
    now: datetime | None = None,
) -> list[datetime]:
    """
    Find available publishing slots.

    If schedule_after is configured, search from that date inclusively,
    skipping occupied slots.

    Otherwise, preserve the existing behavior of searching after the
    latest already-scheduled publication.
    """

    if type(number_of_slots) is not int or number_of_slots < 0:
        raise ValueError("number_of_slots must be a non-negative integer.")

    if number_of_slots == 0:
        return []

    timezone = config["_timezone_object"]
    publish_time = config["_time_object"]
    publishing_days = set(config["publishing_days"])
    schedule_after = config.get("_schedule_after_date")

    if now is None:
        now = datetime.now(timezone)
    elif now.tzinfo is None:
        raise ValueError("now must be timezone-aware.")
    else:
        now = now.astimezone(timezone)

    # A calendar date is occupied as soon as any video has a
    # scheduled publication timestamp on that date. The clock time
    # does not matter: one video maximum per local calendar date.
    occupied_dates = set()
    latest_scheduled = None

    for video in scheduled_videos:
        status = video.get("status", {})

        if not isinstance(status, dict):
            continue

        # Only private videos with publishAt are treated as scheduled.
        if status.get("privacyStatus") != "private":
            continue

        publish_at = status.get("publishAt")

        if not publish_at:
            continue

        local_time = parse_youtube_datetime(
            publish_at,
            timezone,
        ).replace(second=0, microsecond=0)

        occupied_dates.add(local_time.date())

        if (
            latest_scheduled is None
            or local_time > latest_scheduled
        ):
            latest_scheduled = local_time

    # Determine the earliest candidate date.
    candidate_date = now.date()

    if schedule_after is not None:
        # Manual mode: schedule_after is inclusive.
        # The latest scheduled publication is not a boundary.
        candidate_date = max(candidate_date, schedule_after)

    elif latest_scheduled is not None:
        # Automatic mode: preserve the original behavior.
        candidate_date = max(
            candidate_date,
            latest_scheduled.date(),
        )

    available = []

    # Two years is a generous safety horizon for a normal draft queue.
    for _ in range(366 * 2):
        if candidate_date.weekday() in publishing_days:
            candidate = datetime.combine(
                candidate_date,
                publish_time,
                tzinfo=timezone,
            )

            is_after_now = candidate > now

            # Apply the latest-publication boundary only in automatic mode.
            is_after_latest = (
                schedule_after is not None
                or latest_scheduled is None
                or candidate > latest_scheduled
            )

            is_unoccupied = candidate.date() not in occupied_dates

            if is_after_now and is_after_latest and is_unoccupied:
                available.append(candidate)

                if len(available) == number_of_slots:
                    return available

        candidate_date += timedelta(days=1)

    raise RuntimeError(
        "Could not find enough available publishing slots "
        "within the two-year planning horizon."
    )


def make_video_entry(
    video: dict,
    proposed_publish_at: datetime,
    config: dict,
) -> dict:
    """Create one editable preschedule entry using configured defaults."""

    snippet = video.get("snippet", {})
    status = video.get("status", {})
    content = video.get("contentDetails", {})
    paid_details = video.get("paidProductPlacementDetails", {})

    if not isinstance(snippet, dict) or not isinstance(status, dict):
        raise ValueError(
            f"{video.get('id', 'Unknown video')}: invalid video metadata."
        )

    return {
        "video_id": video["id"],
        "sequence_number": get_title_sequence(
            snippet.get("title", "")
        ),
        "original_metadata": {
            "snippet": snippet,
            "status": status,
            "contentDetails": content,
            "paidProductPlacementDetails": paid_details,
            "recordingDetails": video.get("recordingDetails", {}),
            "localizations": video.get("localizations", {}),
        },
        "proposed": {
            "metadata": {
                # Preserve the existing title; it is not a default.
                "title": snippet.get("title", ""),
                "description": "",
                "tags": [],
                "category_id": "22",
                "default_language": "en-US",
            },
            "settings": {
                "privacy_status": "private",
                "publish_at": proposed_publish_at.isoformat(),
                "license": "youtube",
                "embeddable": True,
                "public_stats_viewable": True,
                "made_for_kids": False,
            },
            "disclosures": {
                "paid_promotion": config["default_disclosures"][
                    "paid_promotion"
                ],
                "ai_assistance_used": config["default_disclosures"][
                    "ai_assistance_used"
                ],
                "contains_synthetic_media": config[
                    "default_disclosures"
                ]["contains_synthetic_media"],
                "manual_review_required": [
                    "Confirm paid-promotion disclosure in YouTube Studio.",
                    (
                        "Assess whether this video contains realistic "
                        "altered or synthetic content."
                    ),
                ],
            },
        },
        "validation": {
            "video_id_preserved": True,
            "is_currently_private": (
                status.get("privacyStatus") == "private"
            ),
            "has_no_existing_publish_time": (
                not status.get("publishAt")
            ),
            "sequence_number_valid": (
                get_title_sequence(snippet.get("title", "")) is not None
            ),
        },
    }


def generate_preschedule(
    output_path: str | Path | None = None,
) -> Path:
    """
    Retrieve drafts and write a new preschedule file without overwriting.

    Every generation retrieves current YouTube data and recalculates
    draft publication dates from the latest existing scheduled video.
    """

    destination = (
        PRESCHEDULE_FILE
        if output_path is None
        else Path(output_path)
    )

    if destination.exists():
        raise FileExistsError(
            f"{destination} already exists. "
            "It may contain manual edits. Choose another filename "
            "or move the existing file before generating."
        )

    config = load_publishing_config()

    channel = get_my_channel()
    video_ids = get_uploaded_video_ids()
    videos = get_video_details(video_ids)

    returned_ids = {
        video["id"]
        for video in videos
        if isinstance(video, dict) and isinstance(video.get("id"), str)
    }

    missing_ids = sorted(set(video_ids) - returned_ids)

    drafts = sort_draft_videos(
        [
            video
            for video in videos
            if isinstance(video, dict) and is_draft_video(video)
        ]
    )

    scheduled_videos = [
        video
        for video in videos
        if (
            isinstance(video, dict)
            and isinstance(video.get("status"), dict)
            and video["status"].get("privacyStatus") == "private"
            and video["status"].get("publishAt")
        )
    ]

    slots = find_available_slots(
        len(drafts),
        scheduled_videos,
        config,
    )

    entries = [
        make_video_entry(video, slot, config)
        for video, slot in zip(drafts, slots)
    ]

    duplicate_numbers = find_duplicate_sequence_numbers(drafts)

    timezone = config["_timezone_object"]

    latest_scheduled_at = None

    if scheduled_videos:
        latest_scheduled_at = max(
            parse_youtube_datetime(
                video["status"]["publishAt"],
                timezone,
            )
            for video in scheduled_videos
        )

    document = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone).isoformat(),
        "channel": {
            "title": channel.get("snippet", {}).get("title"),
            "channel_id": channel.get("id"),
        },
        "schedule": {
            "timezone": config["timezone"],
            "schedule_after": config["schedule_after"],
            "publishing_days": config["publishing_days"],
            "publishing_time": config["publishing_time"],
            "latest_existing_scheduled_publication": (
                latest_scheduled_at.isoformat()
                if latest_scheduled_at is not None
                else None
            ),
        },
        "retrieval_summary": {
            "video_ids_found": len(video_ids),
            "video_resources_returned": len(videos),
            "missing_video_ids": missing_ids,
            "drafts_found": len(drafts),
            "scheduled_videos_found": len(scheduled_videos),
            "duplicate_sequence_numbers": duplicate_numbers,
        },
        "videos": entries,
    }

    destination.parent.mkdir(parents=True, exist_ok=True)

    serialized = json.dumps(
        document,
        indent=2,
        ensure_ascii=False,
    ) + "\n"

    # Exclusive creation prevents overwriting an existing file.
    created = False

    try:
        with destination.open("x", encoding="utf-8") as file:
            created = True
            file.write(serialized)
    except FileExistsError:
        raise FileExistsError(
            f"{destination} already exists. No file was overwritten."
        ) from None
    except Exception:
        if created:
            destination.unlink(missing_ok=True)
        raise

    return destination
