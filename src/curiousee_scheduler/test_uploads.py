
"""Test retrieval of the channel's uploaded video IDs."""

import sys

sys.path.insert(0, "src")

from curiousee_scheduler.youtube import (
    get_my_channel,
    get_uploads_playlist_id,
    get_uploaded_video_ids,
)


def main():
    channel = get_my_channel()

    print("\nAuthenticated YouTube channel")
    print("-" * 45)
    print(f"Channel: {channel['snippet']['title']}")
    print(f"Channel ID: {channel['id']}")

    playlist_id = get_uploads_playlist_id()

    print(f"\nUploads playlist ID: {playlist_id}")

    video_ids = get_uploaded_video_ids()

    print(f"\nTotal uploaded videos found: {len(video_ids)}")

    print("\nFirst 10 video IDs:")
    for video_id in video_ids[:10]:
        print(f"- {video_id}")


if __name__ == "__main__":
    main()
