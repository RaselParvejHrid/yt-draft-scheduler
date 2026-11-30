
"""Test retrieval of YouTube video metadata."""

import sys

sys.path.insert(0, "src")

from curiousee_scheduler.youtube import (
    get_uploaded_video_ids,
    get_video_details,
)


def classify_video(video: dict) -> str:
    """Describe the video's API-visible publication state."""

    status = video.get("status", {})

    privacy = status.get("privacyStatus", "unknown")
    publish_at = status.get("publishAt")
    upload_status = status.get("uploadStatus", "unknown")

    if upload_status in {"failed", "rejected", "deleted"}:
        return f"Upload {upload_status}"

    if privacy == "public":
        return "Public"

    if privacy == "unlisted":
        return "Unlisted"

    if privacy == "private" and publish_at:
        return "Scheduled"

    if privacy == "private":
        return "Private — review in YouTube Studio"

    return "Unknown"


def main():
    print("Retrieving video IDs...")

    video_ids = get_uploaded_video_ids()

    print(f"Video IDs found: {len(video_ids)}")

    print("\nRetrieving video metadata...")

    videos = get_video_details(video_ids)

    print(f"Video resources returned: {len(videos)}")

    print("\nVIDEO METADATA")
    print("=" * 90)

    for video in videos:
        snippet = video.get("snippet", {})
        status = video.get("status", {})
        content = video.get("contentDetails", {})
        paid_promotion = video.get("paidProductPlacementDetails", {})

        print(f"\nTitle: {snippet.get('title', 'Unknown')}")
        print(f"Video ID: {video['id']}")
        print(f"Category ID: {snippet.get('categoryId')}")
        print(f"Published at: {snippet.get('publishedAt')}")
        print(f"Privacy: {status.get('privacyStatus')}")
        print(f"Upload status: {status.get('uploadStatus')}")
        print(f"Scheduled at: {status.get('publishAt')}")
        print(f"Duration: {content.get('duration')}")
        print(f"Tags: {snippet.get('tags', [])}")
        print(f"Paid promotion: {paid_promotion.get('hasPaidProductPlacement')}")
        print(f"Made for kids: {status.get('selfDeclaredMadeForKids')}")
        print(f"Synthetic media: {status.get('containsSyntheticMedia')}")
        print(f"Classification: {classify_video(video)}")
        print("-" * 90)

    returned_ids = {video["id"] for video in videos}
    missing_ids = set(video_ids) - returned_ids

    print("\nRETRIEVAL SUMMARY")
    print("=" * 45)
    print(f"IDs requested: {len(video_ids)}")
    print(f"Videos returned: {len(videos)}")
    print(f"IDs not returned: {len(missing_ids)}")

    if missing_ids:
        print("\nSome video IDs were not returned.")
        print("We'll investigate these before preparing the schedule.")


if __name__ == "__main__":
    main()
