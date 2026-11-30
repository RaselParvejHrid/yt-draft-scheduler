"""Persistent execution journal for recoverable scheduling runs."""

import hashlib
import json
import os
import re
import tempfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[2]
JOURNAL_DIR = PROJECT_ROOT / "data" / "scheduling_runs"
JOURNAL_STATES = {"pending", "in_progress", "succeeded", "already_scheduled", "failed", "manual_action_required"}
ALLOWED_TRANSITIONS = {
    "pending": {"in_progress", "already_scheduled", "failed", "manual_action_required"},
    "in_progress": {"succeeded", "already_scheduled", "failed", "manual_action_required"},
    # A live reconciliation can prove that a failed/blocked attempt actually reached YouTube.
    "failed": {"in_progress", "already_scheduled", "manual_action_required"},
    "manual_action_required": {"in_progress", "already_scheduled"},
    "succeeded": set(),
    "already_scheduled": set(),
}
FINGERPRINT_PATTERN = re.compile(r"^[a-f0-9]{64}$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _preschedule_fingerprint(document: dict) -> str:
    serialized = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def get_journal_path(run_id: str) -> Path:
    try:
        validated_id = UUID(run_id)
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("Invalid scheduling run ID.") from error
    return JOURNAL_DIR / f"{validated_id}.json"


def create_execution_journal(document: dict, run_id: str | None = None) -> dict:
    """Create a journal in memory; no file or YouTube operation occurs."""
    if not isinstance(document, dict):
        raise ValueError("Preschedule must be a JSON object.")
    channel = document.get("channel")
    videos = document.get("videos")
    if not isinstance(channel, dict) or not isinstance(channel.get("channel_id"), str) or not channel["channel_id"].strip():
        raise ValueError("Preschedule has no valid channel ID.")
    if not isinstance(videos, list):
        raise ValueError("Preschedule videos must be a list.")
    if run_id is None:
        run_id = str(uuid4())
    else:
        try:
            run_id = str(UUID(run_id))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError("Invalid scheduling run ID.") from error

    now = _utc_now()
    journal_videos = {}
    for entry in videos:
        if not isinstance(entry, dict):
            raise ValueError("Invalid video entry in preschedule.")
        video_id = entry.get("video_id")
        if not isinstance(video_id, str) or not video_id.strip():
            raise ValueError("A video has an invalid Video ID.")
        if video_id in journal_videos:
            raise ValueError(f"Duplicate Video ID in preschedule: {video_id}")
        proposed = entry.get("proposed")
        if not isinstance(proposed, dict) or not isinstance(proposed.get("settings"), dict) or not isinstance(proposed.get("metadata"), dict):
            raise ValueError(f"{video_id}: invalid proposed settings or metadata.")
        publish_at = proposed["settings"].get("publish_at")
        proposed_title = proposed["metadata"].get("title")
        original = entry.get("original_metadata", {})
        if not isinstance(original, dict) or not isinstance(original.get("snippet", {}), dict):
            raise ValueError(f"{video_id}: invalid original metadata.")
        original_title = original.get("snippet", {}).get("title")
        if not isinstance(publish_at, str) or not publish_at.strip():
            raise ValueError(f"{video_id}: missing proposed publication time.")
        if not isinstance(proposed_title, str) or not proposed_title.strip():
            raise ValueError(f"{video_id}: invalid proposed title.")
        if original_title is not None and not isinstance(original_title, str):
            raise ValueError(f"{video_id}: invalid original title.")
        journal_videos[video_id] = {
            "status": "pending", "attempts": 0, "intended_publish_at": publish_at,
            "original_title": original_title, "proposed_title": proposed_title,
            "created_at": now, "updated_at": now, "last_error": None, "api_response": None,
        }
    journal = {
        "journal_version": 1, "run_id": run_id, "channel_id": channel["channel_id"],
        "preschedule_fingerprint": _preschedule_fingerprint(document),
        "created_at": now, "updated_at": now, "videos": journal_videos,
    }
    _validate_journal_structure(journal)
    return journal


def _validate_journal_structure(journal: dict) -> None:
    if not isinstance(journal, dict):
        raise ValueError("Journal root must be an object.")
    if journal.get("journal_version") != 1:
        raise ValueError("Unsupported journal version.")
    get_journal_path(journal.get("run_id"))
    if not isinstance(journal.get("channel_id"), str) or not journal["channel_id"].strip():
        raise ValueError("Journal has no valid channel ID.")
    fingerprint = journal.get("preschedule_fingerprint")
    if not isinstance(fingerprint, str) or not FINGERPRINT_PATTERN.fullmatch(fingerprint):
        raise ValueError("Journal has an invalid preschedule fingerprint.")
    for field in ("created_at", "updated_at"):
        value = journal.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Journal has an invalid {field} timestamp.")
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                raise ValueError
        except ValueError as error:
            raise ValueError(f"Journal has an invalid {field} timestamp.") from error
    videos = journal.get("videos")
    if not isinstance(videos, dict):
        raise ValueError("Journal has no valid videos object.")
    required = {"status", "attempts", "intended_publish_at", "original_title", "proposed_title", "created_at", "updated_at", "last_error", "api_response"}
    for video_id, entry in videos.items():
        if not isinstance(video_id, str) or not video_id.strip() or not isinstance(entry, dict):
            raise ValueError("Journal contains an invalid video entry.")
        missing = required - entry.keys()
        if missing:
            raise ValueError(f"{video_id}: missing journal fields: {', '.join(sorted(missing))}")
        if entry["status"] not in JOURNAL_STATES:
            raise ValueError(f"{video_id}: invalid journal state.")
        if type(entry["attempts"]) is not int or entry["attempts"] < 0:
            raise ValueError(f"{video_id}: invalid attempt count.")
        if not isinstance(entry["intended_publish_at"], str) or not entry["intended_publish_at"].strip():
            raise ValueError(f"{video_id}: invalid intended publication time.")
        for field in ("original_title", "proposed_title"):
            if entry[field] is not None and not isinstance(entry[field], str):
                raise ValueError(f"{video_id}: invalid {field}.")
        for field in ("created_at", "updated_at"):
            value = entry[field]
            try:
                parsed = datetime.fromisoformat(value)
                if parsed.tzinfo is None:
                    raise ValueError
            except (TypeError, ValueError) as error:
                raise ValueError(f"{video_id}: invalid {field}.") from error
        if entry["last_error"] is not None and not isinstance(entry["last_error"], str):
            raise ValueError(f"{video_id}: invalid error information.")
        response = entry["api_response"]
        allowed = {"video_id", "privacy_status", "publish_at", "title"}
        if response is not None and (not isinstance(response, dict) or not set(response).issubset(allowed)):
            raise ValueError(f"{video_id}: invalid API response summary.")


def save_execution_journal(journal: dict) -> Path:
    """Validate and atomically persist the journal."""
    _validate_journal_structure(journal)
    run_id = journal["run_id"]
    path = get_journal_path(run_id)
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    journal["updated_at"] = _utc_now()
    temporary_path = None
    descriptor = None
    try:
        descriptor, name = tempfile.mkstemp(prefix=f".{run_id}_", suffix=".tmp", dir=JOURNAL_DIR)
        temporary_path = Path(name)
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            descriptor = None
            json.dump(journal, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, path)
    except Exception:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise
    return path


def load_execution_journal(path: str | Path) -> dict:
    journal_path = Path(path)
    if not journal_path.is_file():
        raise FileNotFoundError(f"Execution journal not found: {journal_path}")
    try:
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid execution journal JSON: {error}") from error
    _validate_journal_structure(journal)
    if journal_path.name != get_journal_path(journal["run_id"]).name:
        raise ValueError("Journal filename does not match its run ID.")
    return journal


def _summarize_api_response(response: dict | None) -> dict | None:
    if response is None:
        return None
    if not isinstance(response, dict):
        raise ValueError("API response must be an object.")
    summary = {"video_id": response.get("id")}
    status = response.get("status", {})
    snippet = response.get("snippet", {})
    if isinstance(status, dict):
        summary["privacy_status"] = status.get("privacyStatus")
        summary["publish_at"] = status.get("publishAt")
    if isinstance(snippet, dict):
        summary["title"] = snippet.get("title")
    return summary


def update_video_state(journal: dict, video_id: str, status: str, *, error: str | None = None, api_response: dict | None = None, allow_retry: bool = False) -> None:
    """Change a journal state in memory; caller must persist immediately."""
    _validate_journal_structure(journal)
    if type(allow_retry) is not bool:
        raise ValueError("allow_retry must be a boolean.")
    if status not in JOURNAL_STATES:
        raise ValueError(f"Invalid journal state: {status!r}")
    if video_id not in journal["videos"]:
        raise KeyError(f"Video ID is not present in the journal: {video_id}")
    entry = journal["videos"][video_id]
    current = entry["status"]
    if status == current:
        raise ValueError(f"{video_id}: journal is already in state {status!r}.")
    if status not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"{video_id}: transition {current!r} -> {status!r} is not allowed.")
    if current in {"failed", "manual_action_required"} and status == "in_progress" and not allow_retry:
        raise ValueError(f"{video_id}: retry requires allow_retry=True.")
    now = _utc_now()
    entry["status"] = status
    entry["updated_at"] = now
    journal["updated_at"] = now
    if status == "in_progress":
        entry["attempts"] += 1
        entry["last_error"] = None
    elif error is not None:
        entry["last_error"] = str(error)
    elif status in {"succeeded", "already_scheduled"}:
        entry["last_error"] = None
    if api_response is not None:
        entry["api_response"] = _summarize_api_response(api_response)
    _validate_journal_structure(journal)
