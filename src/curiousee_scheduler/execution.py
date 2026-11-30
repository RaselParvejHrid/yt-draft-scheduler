"""Execute and verify recoverable YouTube scheduling operations."""

from copy import deepcopy
from datetime import datetime
from pathlib import Path

from curiousee_scheduler.journal import (
    _validate_journal_structure,
    get_journal_path,
    save_execution_journal,
    update_video_state,
)
from curiousee_scheduler.scheduler import (
    _validate_journal_matches_preschedule,
    confirm_scheduling,
    create_scheduling_journal,
)
from curiousee_scheduler.updates import build_update_plan
from curiousee_scheduler.youtube import get_video_details, update_video_resource


def _parse_datetime(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Timestamp must be a non-empty string.")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError(f"Timestamp has no timezone information: {value}")
    return result


def _get_current_video(video_id: str) -> dict | None:
    videos = get_video_details([video_id])
    if not isinstance(videos, list):
        raise RuntimeError("YouTube returned an invalid video list.")
    matching = [video for video in videos if isinstance(video, dict) and video.get("id") == video_id]
    if len(matching) > 1:
        raise RuntimeError(f"YouTube returned duplicate resources for {video_id}.")
    return matching[0] if matching else None


def _matches_intended_schedule(video: dict, intended_publish_at: str) -> bool:
    status = video.get("status", {})
    if not isinstance(status, dict) or status.get("privacyStatus") != "private":
        return False
    actual = status.get("publishAt")
    if not isinstance(actual, str):
        return False
    try:
        return _parse_datetime(actual) == _parse_datetime(intended_publish_at)
    except (TypeError, ValueError):
        return False


def _is_private_unscheduled(video: dict) -> bool:
    status = video.get("status", {})
    return isinstance(status, dict) and status.get("privacyStatus") == "private" and not status.get("publishAt")


def _verify_update(video: dict, update: dict) -> tuple[bool, list[str]]:
    """Verify every requested writable field that the API returns."""
    errors: list[str] = []
    body = update.get("body", {})
    expected_status = body.get("status", {})
    actual_status = video.get("status", {})
    if not isinstance(expected_status, dict) or not isinstance(actual_status, dict):
        return False, ["YouTube returned an invalid status object."]
    for field in ("privacyStatus", "license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia"):
        if field in expected_status and actual_status.get(field) != expected_status[field]:
            errors.append(f"Verified status field {field} does not match the requested value.")
    expected_publish = expected_status.get("publishAt")
    actual_publish = actual_status.get("publishAt")
    try:
        if _parse_datetime(actual_publish) != _parse_datetime(expected_publish):
            errors.append("The verified publication time does not match the requested time.")
    except (TypeError, ValueError):
        errors.append("The returned publication timestamp is missing or invalid.")

    if "snippet" in body:
        expected_snippet = body["snippet"]
        actual_snippet = video.get("snippet", {})
        if not isinstance(expected_snippet, dict) or not isinstance(actual_snippet, dict):
            errors.append("YouTube returned an invalid snippet object.")
        else:
            for field in ("title", "description", "tags", "categoryId", "defaultLanguage"):
                if field not in expected_snippet:
                    continue
                expected_value = expected_snippet[field]
                actual_value = actual_snippet.get(field)
                if field == "tags":
                    expected_value = expected_value or []
                    actual_value = actual_value or []
                if actual_value != expected_value:
                    errors.append(f"Verified metadata field {field} does not match the requested value.")
    return not errors, errors


def _persist(journal: dict) -> Path:
    return save_execution_journal(journal)


def _transition(journal: dict, video_id: str, status: str, *, error: str | None = None, api_response: dict | None = None, allow_retry: bool = False) -> None:
    """Apply and persist a transition; roll back memory if persistence fails."""
    snapshot = deepcopy(journal)
    try:
        update_video_state(journal, video_id, status, error=error, api_response=api_response, allow_retry=allow_retry)
        _persist(journal)
    except Exception:
        journal.clear()
        journal.update(snapshot)
        raise


def _reconcile_video(journal: dict, video_id: str, current_video: dict, intended_publish_at: str) -> str:
    """Reconcile an uncertain journal state against YouTube's actual state."""
    state = journal["videos"][video_id]["status"]
    if _matches_intended_schedule(current_video, intended_publish_at):
        if state != "already_scheduled":
            _transition(journal, video_id, "already_scheduled")
        return "already_scheduled"
    if _is_private_unscheduled(current_video):
        return "safe_to_schedule"
    if state in {"pending", "in_progress", "failed"}:
        _transition(journal, video_id, "manual_action_required", error="Current YouTube resource is not the intended schedule or an eligible private draft.")
    return "manual_action_required"


def _prepare_retry(journal: dict, video_id: str) -> None:
    state = journal["videos"][video_id]["status"]
    if state in {"failed", "manual_action_required"}:
        _transition(journal, video_id, "in_progress", allow_retry=True)
    elif state == "in_progress":
        # A fresh read proved that the previous request did not schedule this draft.
        _transition(journal, video_id, "failed", error="Previous attempt did not produce the intended schedule; retry is starting.")
        _transition(journal, video_id, "in_progress", allow_retry=True)
    elif state == "pending":
        _transition(journal, video_id, "in_progress")
    else:
        raise RuntimeError(f"{video_id}: cannot prepare an attempt from state {state!r}.")


def _validate_execution_plan(plan: dict) -> tuple[dict, list[dict], dict | None]:
    if not isinstance(plan, dict):
        raise ValueError("Scheduling plan must be an object.")
    document = plan.get("document")
    if not isinstance(document, dict):
        raise ValueError("The scheduling plan has no valid preschedule document.")
    validation = plan.get("validation")
    if not isinstance(validation, dict) or validation.get("valid") is not True:
        raise PermissionError("The scheduling plan has not passed preflight validation.")
    expected_updates = build_update_plan(document)
    updates = plan.get("updates")
    if not isinstance(updates, list) or not updates:
        raise ValueError("The scheduling plan contains no valid updates.")
    if updates != expected_updates:
        raise ValueError("The update requests do not exactly match the approved preschedule document.")
    journal = plan.get("journal")
    if journal is not None:
        _validate_journal_matches_preschedule(document, journal)
        if set(journal["videos"]) != {update["video_id"] for update in updates}:
            raise ValueError("The execution journal Video IDs do not match the update plan.")
    return document, updates, journal


def execute_scheduling_plan(plan: dict, confirmation: str, *, retry_failed: bool = False) -> dict:
    """Execute an approved plan; all state changes are journaled and verified."""
    if type(retry_failed) is not bool:
        raise ValueError("retry_failed must be True or False.")
    if not confirm_scheduling(confirmation):
        raise PermissionError("Scheduling was not confirmed. No YouTube updates were sent.")

    document, updates, journal = _validate_execution_plan(plan)
    if journal is None:
        journal = create_scheduling_journal(plan)
    else:
        # Persist only after the journal and plan have passed integrity checks.
        _persist(journal)

    results = []
    for update in updates:
        video_id = update["video_id"]
        entry = journal["videos"][video_id]
        state = entry["status"]
        result = {"video_id": video_id, "status": None, "message": None, "manual_actions": list(update.get("manual_actions", []))}

        if state in {"succeeded", "already_scheduled"}:
            result.update(status="already_scheduled", message="This operation was already completed.")
            results.append(result)
            continue

        # A recorded failure is not automatically retried. Make this decision
        # before contacting YouTube, so a skipped operation has no side effects
        # and does not consume API quota. The user must explicitly opt in.
        if state in {"failed", "manual_action_required"} and not retry_failed:
            result.update(status="skipped", message="Retry requires retry_failed=True after reviewing the previous failure.")
            results.append(result)
            continue

        try:
            # Reconcile uncertain/in-progress operations before any new update.
            current = _get_current_video(video_id)
            if current is None:
                raise RuntimeError("The video was not returned by YouTube; it may have been deleted or become inaccessible.")
            intended = entry["intended_publish_at"]
            reconciliation = _reconcile_video(journal, video_id, current, intended)

            if reconciliation == "already_scheduled":
                result.update(status="already_scheduled", message="YouTube already contains the intended schedule.")
                results.append(result)
                continue
            if reconciliation == "manual_action_required":
                result.update(status="manual_action_required", message="Current YouTube state requires manual inspection.")
                results.append(result)
                continue

            _prepare_retry(journal, video_id)
            # The in_progress state is durably saved before making the API request.
            update_video_resource(update)
            verified_video = _get_current_video(video_id)
            if verified_video is None:
                raise RuntimeError("The updated video could not be retrieved for post-update verification.")
            verified, verification_errors = _verify_update(verified_video, update)
            if not verified:
                raise RuntimeError("Post-update verification failed: " + "; ".join(verification_errors))
            _transition(journal, video_id, "succeeded", api_response=verified_video)
            result.update(status="succeeded", message="YouTube update completed and was verified.")
        except Exception as error:
            current_state = journal["videos"][video_id]["status"]
            message = f"{type(error).__name__}: {error}"
            if current_state == "in_progress":
                try:
                    _transition(journal, video_id, "failed", error=message)
                except Exception as journal_error:
                    # Keep the durable in_progress marker for safe reconciliation on next run.
                    message += f"; journal persistence also failed: {type(journal_error).__name__}: {journal_error}"
            result.update(status="failed", message=message)
        results.append(result)

    counts = {name: sum(item["status"] == name for item in results) for name in ("succeeded", "already_scheduled", "skipped", "failed", "manual_action_required")}
    journal_path = plan.get("journal_path")
    if not journal_path:
        journal_path = get_journal_path(journal["run_id"])
    return {
        "run_id": journal["run_id"],
        "journal_path": str(journal_path),
        "journal": journal,
        "results": results,
        "summary": {"total": len(results), **counts},
    }
