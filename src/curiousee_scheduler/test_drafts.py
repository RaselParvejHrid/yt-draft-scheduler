
"""Test draft identification and sorting."""

import sys

sys.path.insert(0, "src")

from curiousee_scheduler.drafts import (
    find_duplicate_sequence_numbers,
    get_draft_videos,
    get_title_sequence,
)


def main():
    print("Retrieving and sorting draft videos...")

    drafts = get_draft_videos()

    print(f"\nDraft videos found: {len(drafts)}")
    print("=" * 90)

    for position, video in enumerate(drafts, start=1):
        title = video.get("snippet", {}).get("title", "")
        sequence = get_title_sequence(title)

        sequence_display = (
            f"{sequence:03d}"
            if sequence is not None
            else "NO PREFIX"
        )

        print(
            f"{position:03d}. [{sequence_display}] "
            f"{title}"
        )

        print(f"     Video ID: {video['id']}")

    print("\nVALIDATION")
    print("=" * 45)

    unnumbered = [
        video
        for video in drafts
        if get_title_sequence(
            video.get("snippet", {}).get("title", "")
        ) is None
    ]

    duplicates = find_duplicate_sequence_numbers(drafts)

    print(f"Unnumbered drafts: {len(unnumbered)}")
    print(f"Duplicate sequence numbers: {duplicates}")

    if unnumbered:
        print("\nTitles without a valid three-digit prefix:")

        for video in unnumbered:
            print(f"- {video.get('snippet', {}).get('title', '')}")

    if duplicates:
        print("\nDuplicate sequence numbers need your attention.")

    print("\nSorting test completed.")


if __name__ == "__main__":
    main()
