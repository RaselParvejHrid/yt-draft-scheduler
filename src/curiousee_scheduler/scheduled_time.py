"""Change every existing scheduled video's publication time to 8:00 PM Dhaka time.

Only status.publishAt and status.privacyStatus are sent to YouTube.
No title, description, tags, or other video settings are changed.
"""

from collections import defaultdict
from datetime import datetime, time
from zoneinfo import ZoneInfo

from curiousee_scheduler.youtube import (
    get_uploaded_video_ids,
    get_video_details,
    update_video_resource,
)

TIMEZONE = ZoneInfo("Asia/Dhaka")
TARGET_TIME = time(20, 0)


def _parse_publish_at(value: str) -> datetime:
    """Parse YouTube's ISO-8601 timestamp and convert it to Dhaka time."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing scheduled publication timestamp.")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("YouTube returned a timestamp without a timezone.")
    return parsed.astimezone(TIMEZONE)


def _scheduled_videos() -> list[dict]:
    """Retrieve all uploaded videos and retain only currently scheduled ones."""
    video_ids = get_uploaded_video_ids()
    videos = get_video_details(video_ids)
    if not isinstance(videos, list):
        raise RuntimeError("YouTube returned an invalid video list.")

    scheduled = []
    for video in videos:
        if not isinstance(video, dict) or not isinstance(video.get("id"), str):
            continue
        status = video.get("status")
        if not isinstance(status, dict):
            continue
        # Scheduled videos are private and have a future publishAt timestamp.
        if status.get("privacyStatus") != "private":
            continue
        publish_at = status.get("publishAt")
        if isinstance(publish_at, str) and publish_at.strip():
            scheduled.append(video)
    return scheduled


def set_scheduled_videos_to_8pm() -> None:
    """Set scheduled videos to 8 PM on their existing Dhaka calendar dates."""
    print("\\nRetrieving currently scheduled videos from YouTube...")
    videos = _scheduled_videos()

    if not videos:
        print("No currently scheduled videos were found. Nothing changed.")
        return

    now = datetime.now(TIMEZONE)
    changes = []
    occupied_dates: dict[object, list[str]] = defaultdict(list)

    # Validate the entire set before making the first API update.
    for video in videos:
        video_id = video["id"]
        status = video["status"]
        try:
            current = _parse_publish_at(status["publishAt"])
        except (KeyError, TypeError, ValueError) as error:
            raise RuntimeError(
                f"Cannot safely interpret the scheduled time for video {video_id}."
            ) from error

        occupied_dates[current.date()].append(video_id)
        target = datetime.combine(current.date(), TARGET_TIME, tzinfo=TIMEZONE)

        if target <= now:
            # Never allow a past publishAt value: YouTube documents that this
            # can publish the video immediately.
            changes.append((video_id, current, target, "skipped_past"))
        elif current == target:
            changes.append((video_id, current, target, "already_8pm"))
        else:
            changes.append((video_id, current, target, "update"))

    duplicate_dates = {
        day: ids for day, ids in occupied_dates.items() if len(ids) > 1
    }
    if duplicate_dates:
        dates = ", ".join(day.isoformat() for day in sorted(duplicate_dates))
        raise RuntimeError(
            "Safety stop: multiple scheduled videos occupy the same Dhaka "
            f"calendar date ({dates}). No videos were changed."
        )

    to_update = [item for item in changes if item[3] == "update"]
    skipped_past = sum(item[3] == "skipped_past" for item in changes)
    already_8pm = sum(item[3] == "already_8pm" for item in changes)

    print(
        f"Found {len(videos)} scheduled video(s); "
        f"{len(to_update)} need a time change."
    )
    if skipped_past:
        print(
            f"{skipped_past} video(s) will be left unchanged because "
            "8:00 PM on their existing date has passed."
        )
    if already_8pm:
        print(f"{already_8pm} video(s) are already scheduled for 8:00 PM.")

    if not to_update:
        print("Nothing needs to be updated.")
        return

    confirmation = input(
        '\\nType SET 8PM to change the scheduled publication times: '
    ).strip()
    if confirmation != "SET 8PM":
        print("Cancelled. No YouTube videos were changed.")
        return

    succeeded = 0
    failed = 0
    print("\\nUpdating scheduled publication times...")

    for video_id, current, target, action in to_update:
        intended = target.isoformat()
        update = {
            "video_id": video_id,
            "parts": ["status"],
            "body": {
                "id": video_id,
                "status": {
                    "privacyStatus": "private",
                    "publishAt": intended,
                },
            },
        }

        try:
            update_video_resource(update)
            verified = get_video_details([video_id])
            matches = [
                item for item in verified
                if isinstance(item, dict) and item.get("id") == video_id
            ]
            if len(matches) != 1:
                raise RuntimeError("Could not retrieve the updated video exactly once.")

            actual_status = matches[0].get("status", {})
            if (
                not isinstance(actual_status, dict)
                or actual_status.get("privacyStatus") != "private"
                or _parse_publish_at(actual_status.get("publishAt")) != target
            ):
                raise RuntimeError("YouTube's returned publication time did not match.")

            succeeded += 1
        except Exception:
            failed += 1

    print(
        f"Finished. Successfully updated and verified: {succeeded}. "
        f"Failed or unverified: {failed}. "
        f"Skipped because 8:00 PM had passed: {skipped_past}. "
        f"Already at 8:00 PM: {already_8pm}."
    )
    if failed:
        print(
            "Some updates failed or could not be verified. "
            "Check those scheduled times in YouTube Studio."
        )
