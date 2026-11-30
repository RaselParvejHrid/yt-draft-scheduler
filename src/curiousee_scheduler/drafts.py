
"""Draft video selection and ordering."""

import re
from collections import Counter

from curiousee_scheduler.youtube import (
    get_uploaded_video_ids,
    get_video_details,
)


TITLE_PREFIX_PATTERN = re.compile(r"^\s*(\d{3})(?!\d)")


def get_title_sequence(title: str) -> int | None:
    """Extract the three-digit sequence number at the start of a title."""

    match = TITLE_PREFIX_PATTERN.match(title)

    if not match:
        return None

    return int(match.group(1))


def is_draft_video(video: dict) -> bool:
    """Identify a draft using the agreed project rule."""

    status = video.get("status", {})

    return (
        status.get("privacyStatus") == "private"
        and not status.get("publishAt")
    )


def sort_draft_videos(videos: list[dict]) -> list[dict]:
    """Sort numbered drafts first, followed by unnumbered drafts."""

    return sorted(
        videos,
        key=lambda video: (
            get_title_sequence(
                video.get("snippet", {}).get("title", "")
            ) is None,
            get_title_sequence(
                video.get("snippet", {}).get("title", "")
            ) if get_title_sequence(
                video.get("snippet", {}).get("title", "")
            ) is not None else 0,
            video.get("snippet", {}).get("title", "").casefold(),
            video.get("id", ""),
        ),
    )


def get_draft_videos() -> list[dict]:
    """Retrieve all videos and return the sorted draft videos."""

    video_ids = get_uploaded_video_ids()
    videos = get_video_details(video_ids)

    drafts = [
        video
        for video in videos
        if is_draft_video(video)
    ]

    return sort_draft_videos(drafts)


def find_duplicate_sequence_numbers(
    videos: list[dict],
) -> list[int]:
    """Find sequence numbers used by more than one draft."""

    numbers = [
        get_title_sequence(
            video.get("snippet", {}).get("title", "")
        )
        for video in videos
    ]

    counts = Counter(number for number in numbers if number is not None)

    return sorted(
        number
        for number, count in counts.items()
        if count > 1
    )
