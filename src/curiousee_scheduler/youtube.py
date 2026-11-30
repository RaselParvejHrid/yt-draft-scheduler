
"""YouTube Data API v3 service and video retrieval."""

from googleapiclient.discovery import build

from curiousee_scheduler.auth import get_credentials


def get_youtube_service():
    """Create an authorized YouTube Data API v3 service."""

    credentials = get_credentials()

    return build(
        "youtube",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )


def get_my_channel() -> dict:
    """Retrieve the channel associated with the authorized identity."""

    youtube = get_youtube_service()

    response = (
        youtube.channels()
        .list(
            part="snippet,contentDetails",
            mine=True,
        )
        .execute()
    )

    channels = response.get("items", [])

    if not channels:
        raise RuntimeError(
            "No YouTube channel was returned for the authorized identity."
        )

    if len(channels) > 1:
        raise RuntimeError(
            "Multiple channels were returned. Select the intended channel "
            "before retrieving videos."
        )

    return channels[0]


def get_uploads_playlist_id() -> str:
    """Retrieve the channel's uploads playlist ID."""

    channel = get_my_channel()

    uploads_playlist_id = (
        channel.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads")
    )

    if not uploads_playlist_id:
        raise RuntimeError(
            "The channel's uploads playlist ID was not available."
        )

    return uploads_playlist_id


def get_uploaded_video_ids() -> list[str]:
    """Retrieve every video ID from the uploads playlist."""

    youtube = get_youtube_service()
    playlist_id = get_uploads_playlist_id()

    video_ids = []
    next_page_token = None

    while True:
        request_parameters = {
            "part": "contentDetails",
            "playlistId": playlist_id,
            "maxResults": 50,
        }

        if next_page_token:
            request_parameters["pageToken"] = next_page_token

        response = (
            youtube.playlistItems()
            .list(**request_parameters)
            .execute()
        )

        for item in response.get("items", []):
            video_id = (
                item.get("contentDetails", {}).get("videoId")
            )

            if video_id:
                video_ids.append(video_id)

        next_page_token = response.get("nextPageToken")

        if not next_page_token:
            break

    return video_ids





def get_video_details(video_ids: list[str]) -> list[dict]:
    """Retrieve metadata for video IDs in batches of up to 50."""

    if not video_ids:
        return []

    youtube = get_youtube_service()

    videos = []

    # YouTube videos.list accepts a maximum of 50 IDs per request.
    for start in range(0, len(video_ids), 50):
        batch = video_ids[start:start + 50]

        response = (
            youtube.videos()
            .list(
                part=(
                    "snippet,"
                    "status,"
                    "contentDetails,"
                    "paidProductPlacementDetails,"
                    "recordingDetails,"
                    "localizations"
                ),
                id=",".join(batch),
            )
            .execute()
        )

        videos.extend(response.get("items", []))

    return videos



def update_video_resource(update: dict) -> dict:
    """Update an existing YouTube video using a prepared request."""

    video_id = update["video_id"]
    parts = update["parts"]
    body = update["body"]

    if not video_id or body.get("id") != video_id:
        raise ValueError(
            "The request Video ID does not match its resource ID."
        )

    if not parts or any(
        part not in {"snippet", "status"}
        for part in parts
    ):
        raise ValueError(
            "The update request contains an unsupported resource part."
        )

    if set(parts) != (set(body) - {"id"}):
        raise ValueError(
            "The request parts do not match the body properties."
        )

    youtube = get_youtube_service()

    response = (
        youtube.videos()
        .update(
            part=",".join(parts),
            body=body,
        )
        .execute()
    )

    if response.get("id") != video_id:
        raise RuntimeError(
            "YouTube returned a different Video ID than requested."
        )

    return response

