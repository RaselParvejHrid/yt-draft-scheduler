import sys

sys.path.insert(0, "src")

from googleapiclient.errors import HttpError

from curiousee_scheduler.youtube import get_my_channel


def main():
    try:
        channel = get_my_channel()

        channel_id = channel["id"]
        snippet = channel.get("snippet", {})
        content_details = channel.get("contentDetails", {})
        uploads_playlist = (
            content_details.get("relatedPlaylists", {}).get("uploads")
        )

        print("\nYouTube API connection successful!")
        print("-" * 45)
        print(f"Channel ID: {channel_id}")
        print(f"Channel title: {snippet.get('title', 'Unknown')}")
        print(f"Description: {snippet.get('description', 'Not available')}")
        print(f"Uploads playlist ID: {uploads_playlist or 'Not available'}")
        print("-" * 45)

    except HttpError as error:
        print("\nYouTube API request failed.")
        print(f"HTTP status: {error.resp.status}")
        print(f"Reason: {error.reason}")

    except Exception as error:
        print(f"\nError: {error}")


if __name__ == "__main__":
    main()
