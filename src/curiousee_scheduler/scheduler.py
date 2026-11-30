
"""Prepare and review recoverable YouTube scheduling operations."""

from pathlib import Path

from curiousee_scheduler.validation import (
    load_preschedule,
    validate_preschedule,
)
from curiousee_scheduler.updates import build_update_plan
from curiousee_scheduler.journal import (
    create_execution_journal,
    save_execution_journal,
    _validate_journal_structure,
)


class SchedulingPreflightError(RuntimeError):
    """Raised when scheduling preparation cannot safely continue."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__(
            "Scheduling preflight failed:\n"
            + "\n".join(f"- {error}" for error in self.errors)
        )


def _validate_journal_matches_preschedule(
    document: dict,
    journal: dict,
) -> None:
    """Verify that a journal belongs to this exact preschedule and channel."""

    try:
        _validate_journal_structure(journal)

    except (TypeError, ValueError) as error:
        raise SchedulingPreflightError(
            [f"The supplied execution journal is invalid: {error}"]
        ) from error

    channel = document.get("channel", {})

    if journal.get("channel_id") != channel.get("channel_id"):
        raise SchedulingPreflightError(
            ["The execution journal belongs to another channel."]
        )

    try:
        expected = create_execution_journal(
            document,
            run_id=journal.get("run_id"),
        )

    except (TypeError, ValueError) as error:
        raise SchedulingPreflightError(
            [f"Unable to verify the preschedule fingerprint: {error}"]
        ) from error

    if (
        journal.get("preschedule_fingerprint")
        != expected.get("preschedule_fingerprint")
    ):
        raise SchedulingPreflightError(
            [
                "The preschedule has changed since this execution "
                "journal was created. Recovery is blocked."
            ]
        )

    journal_videos = journal.get("videos")

    if not isinstance(journal_videos, dict):
        raise SchedulingPreflightError(
            ["The execution journal has no valid videos object."]
        )

    document_videos = document.get("videos")

    if not isinstance(document_videos, list):
        raise SchedulingPreflightError(
            ["The preschedule has no valid videos array."]
        )

    document_ids = {
        entry.get("video_id")
        for entry in document_videos
        if isinstance(entry, dict)
    }

    if None in document_ids or document_ids != set(journal_videos):
        raise SchedulingPreflightError(
            ["The journal's Video IDs do not match the preschedule."]
        )


def _build_recovery_actions(
    updates: list[dict],
    journal: dict | None,
) -> dict[str, str]:
    """Describe the safe next action without sending API requests."""

    actions = {}

    journal_videos = (
        journal.get("videos", {})
        if isinstance(journal, dict)
        else {}
    )

    for update in updates:
        video_id = update.get("video_id")

        if not isinstance(video_id, str):
            raise SchedulingPreflightError(
                ["An update request has no valid Video ID."]
            )

        if journal is None:
            actions[video_id] = "schedule"
            continue

        entry = (
            journal_videos.get(video_id)
            if isinstance(journal_videos, dict)
            else None
        )

        if not isinstance(entry, dict):
            raise SchedulingPreflightError(
                [f"{video_id}: missing or invalid journal entry."]
            )

        state = entry.get("status")

        if state == "pending":
            actions[video_id] = "schedule"

        elif state in {"succeeded", "already_scheduled"}:
            actions[video_id] = "already_completed"

        elif state == "in_progress":
            actions[video_id] = "reconcile_required"

        elif state in {"failed", "manual_action_required"}:
            actions[video_id] = "investigation_required"

        else:
            raise SchedulingPreflightError(
                [f"{video_id}: unsupported journal status {state!r}."]
            )

    return actions




def _load_and_validate_selected_preschedule(
    journal: dict | None,
    preschedule_path: str | Path | None,
) -> tuple[dict, dict]:
    """Load and validate the selected preschedule safely."""

    selected_path = (
        Path(preschedule_path)
        if preschedule_path is not None
        else None
    )

    # Recovery must verify the journal against the exact
    # preschedule before making live YouTube validation calls.
    if journal is not None:
        document = (
            load_preschedule(selected_path)
            if selected_path is not None
            else load_preschedule()
        )

        _validate_journal_matches_preschedule(
            document,
            journal,
        )

        validation = validate_preschedule(
            journal=journal,
            preschedule_path=selected_path,
        )

    else:
        # For a new run, validation happens before loading,
        # preserving the existing preflight safety behavior.
        validation = validate_preschedule(
            preschedule_path=selected_path,
        )

        if (
            not isinstance(validation, dict)
            or validation.get("valid") is not True
        ):
            errors = (
                validation.get(
                    "errors",
                    ["Preschedule validation failed."],
                )
                if isinstance(validation, dict)
                else ["Preschedule validation returned an invalid result."]
            )

            raise SchedulingPreflightError(errors)

        document = (
            load_preschedule(selected_path)
            if selected_path is not None
            else load_preschedule()
        )

    if (
        not isinstance(validation, dict)
        or validation.get("valid") is not True
    ):
        errors = (
            validation.get(
                "errors",
                ["Preschedule validation failed."],
            )
            if isinstance(validation, dict)
            else ["Preschedule validation returned an invalid result."]
        )

        raise SchedulingPreflightError(errors)

    return document, validation


def prepare_scheduling_run(
    journal: dict | None = None,
    preschedule_path: str | Path | None = None,
) -> dict:
    """Validate a selected preschedule and prepare update requests.

    This function never modifies YouTube.
    """

    document, validation = (
        _load_and_validate_selected_preschedule(
            journal,
            preschedule_path,
        )
    )

    updates = build_update_plan(document)

    if len(updates) != len(document["videos"]):
        raise SchedulingPreflightError(
            [
                "The number of update requests does not match "
                "the number of prescheduled videos."
            ]
        )

    actions = _build_recovery_actions(
        updates,
        journal,
    )

    selected_path = (
        str(Path(preschedule_path))
        if preschedule_path is not None
        else None
    )

    return {
        "document": document,
        "updates": updates,
        "validation": validation,
        "journal": journal,
        "journal_path": None,
        "preschedule_path": selected_path,
        "recovery_actions": actions,
    }




def create_scheduling_journal(plan: dict) -> dict:
    """Create and persist a journal before the first YouTube update."""

    if not isinstance(plan, dict):
        raise ValueError(
            "Scheduling plan must be an object."
        )

    if plan.get("journal") is not None:
        raise ValueError(
            "This plan already belongs to an existing journal."
        )

    validation = plan.get("validation")

    if (
        not isinstance(validation, dict)
        or validation.get("valid") is not True
    ):
        raise ValueError(
            "A successfully validated plan is required before "
            "creating an execution journal."
        )

    document = plan.get("document")

    if not isinstance(document, dict):
        raise ValueError(
            "Scheduling plan has no valid document."
        )

    expected_updates = build_update_plan(document)

    if not expected_updates:
        raise ValueError(
            "There are no videos to schedule. "
            "An execution journal will not be created."
        )

    if plan.get("updates") != expected_updates:
        raise ValueError(
            "The update plan does not match the preschedule document."
        )

    journal = create_execution_journal(document)
    path = save_execution_journal(journal)

    plan["journal"] = journal
    plan["journal_path"] = path
    plan["recovery_actions"] = _build_recovery_actions(
        plan["updates"],
        journal,
    )

    return journal


def format_scheduling_summary(plan: dict) -> str:
    """Create a human-readable review summary without side effects."""

    if (
        not isinstance(plan, dict)
        or not isinstance(plan.get("document"), dict)
    ):
        raise ValueError(
            "Cannot summarize an invalid scheduling plan."
        )

    document = plan["document"]
    updates = plan.get("updates")

    if (
        not isinstance(updates, list)
        or len(updates) != len(document.get("videos", []))
    ):
        raise ValueError(
            "Update requests and preschedule entries do not match."
        )

    actions = plan.get("recovery_actions", {})
    timezone = document["schedule"]["timezone"]

    lines = [
        "",
        "=" * 72,
        "CURIOUSEE SCHEDULER — FINAL REVIEW",
        "=" * 72,
        f"Channel: {document['channel'].get('title')}",
        f"Channel ID: {document['channel']['channel_id']}",
        f"Timezone: {timezone}",
        f"Preschedule file: {plan.get('preschedule_path') or 'Default file'}",
        f"Videos in plan: {len(updates)}",
        "",
        "PROPOSED OPERATIONS",
        "-" * 72,
    ]

    if not updates:
        lines.extend(
            [
                "",
                "No draft videos were found.",
                "There are no scheduling operations to execute.",
            ]
        )

    for number, (entry, update) in enumerate(
        zip(document["videos"], updates),
        start=1,
    ):
        if entry.get("video_id") != update.get("video_id"):
            raise ValueError(
                "Update order or Video IDs do not match the preschedule."
            )

        proposed = entry.get("proposed", {})
        metadata = proposed.get("metadata", {})
        settings = proposed.get("settings", {})
        disclosures = proposed.get("disclosures", {})

        lines.extend(
            [
                "",
                f"{number}. {metadata.get('title', '(untitled)')}",
                f"   Video ID: {update['video_id']}",
                f"   Publication: {settings.get('publish_at')}",
                f"   Timezone: {timezone}",
                f"   API parts: {', '.join(update.get('parts', []))}",
                "   Metadata changes: "
                + (
                    ", ".join(
                        update.get("changed_metadata_fields", [])
                    )
                    or "None"
                ),
                "   Recovery action: "
                + actions.get(update["video_id"], "schedule"),
                "   AI assistance recorded: "
                + str(disclosures.get("ai_assistance_used")),
                "   Synthetic-media disclosure: "
                + str(disclosures.get("contains_synthetic_media")),
                "   Paid promotion: MANUAL YOUTUBE STUDIO ACTION",
            ]
        )

    lines.extend(
        [
            "",
            "-" * 72,
            "IMPORTANT",
            "1. Existing videos will be updated, not re-uploaded.",
            "2. Videos will remain private until scheduled publication.",
            "3. Paid-promotion disclosure must be handled in YouTube Studio.",
            "4. No operation should publish a video immediately.",
            "5. Uncertain operations must be reconciled before retry.",
            "6. This review does not send YouTube update requests.",
            "",
            "This is a review summary, not an execution confirmation.",
            "=" * 72,
        ]
    )

    return "\n".join(lines)


def confirm_scheduling(confirmation: str) -> bool:
    """Accept only the exact, explicit scheduling confirmation."""

    return (
        isinstance(confirmation, str)
        and confirmation.strip() == "SCHEDULE"
    )
