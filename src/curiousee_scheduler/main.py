
"""Main application interface for Curiousee Scheduler."""

from datetime import datetime
from pathlib import Path

from curiousee_scheduler.execution import execute_scheduling_plan
from curiousee_scheduler.journal import (
    JOURNAL_DIR,
    load_execution_journal,
    _preschedule_fingerprint,
)
from curiousee_scheduler.preschedule import generate_preschedule
from curiousee_scheduler.reports import write_scheduling_report
from curiousee_scheduler.scheduled_time import set_scheduled_videos_to_8pm
from curiousee_scheduler.scheduler import (
    SchedulingPreflightError,
    confirm_scheduling,
    format_scheduling_summary,
    prepare_scheduling_run,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

UNFINISHED_STATES = {
    "pending",
    "in_progress",
    "failed",
    "manual_action_required",
}


def generate_review_file() -> Path:
    """Generate a fresh preschedule without overwriting existing files."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for number in range(100):
        suffix = f"_{number:02d}" if number else ""

        destination = (
            DATA_DIR
            / f"preschedule_review_{timestamp}{suffix}.json"
        )

        try:
            return generate_preschedule(output_path=destination)

        except FileExistsError:
            continue

    raise RuntimeError(
        "Could not find an unused preschedule filename."
    )


def select_reviewed_preschedule() -> Path | None:
    """Let the user select an existing preschedule for validation."""

    candidates = sorted(
        DATA_DIR.glob("preschedule_review_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not candidates:
        print("\nNo preschedule review files were found.")
        print("Choose option 1 to prepare a preschedule first.")
        return None

    print("\nExisting preschedule review files:")

    for index, path in enumerate(candidates, start=1):
        modified = datetime.fromtimestamp(
            path.stat().st_mtime
        ).strftime("%Y-%m-%d %H:%M:%S")

        print(f"\n{index}. {path.name}")
        print(f"   Last modified: {modified}")

    selection = input(
        "\nSelect the JSON file you reviewed and edited "
        "(or press Enter to cancel): "
    ).strip()

    if not selection:
        return None

    if not selection.isdigit():
        print("\nInvalid selection.")
        return None

    index = int(selection)

    if index < 1 or index > len(candidates):
        print("\nSelection is outside the available range.")
        return None

    return candidates[index - 1]


def find_unfinished_journals() -> list[dict]:
    """Find journals containing operations that are not completed."""

    if not JOURNAL_DIR.exists():
        return []

    unfinished = []

    for path in JOURNAL_DIR.glob("*.json"):
        journal = load_execution_journal(path)

        videos = journal.get("videos", {})

        if not isinstance(videos, dict):
            raise ValueError(
                f"Invalid videos section in journal: {path}"
            )

        states = {
            entry.get("status")
            for entry in videos.values()
            if isinstance(entry, dict)
        }

        if states & UNFINISHED_STATES:
            unfinished.append({
                "path": path,
                "journal": journal,
            })

    unfinished.sort(
        key=lambda item: item["journal"].get("created_at", "")
    )

    return unfinished


def find_matching_preschedule(journal: dict) -> Path | None:
    """Find the exact preschedule associated with a journal."""

    expected_fingerprint = journal.get(
        "preschedule_fingerprint"
    )

    if not isinstance(expected_fingerprint, str):
        return None

    candidates = sorted(
        DATA_DIR.glob("preschedule*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    for path in candidates:
        try:
            import json

            document = json.loads(
                path.read_text(encoding="utf-8")
            )

            if not isinstance(document, dict):
                continue

            fingerprint = _preschedule_fingerprint(document)

            if fingerprint == expected_fingerprint:
                return path

        except (OSError, ValueError, TypeError):
            continue

    return None


def prepare_preschedule_operation() -> None:
    """Retrieve current drafts and generate a review file."""

    print("\nPreparing a new preschedule...")

    path = generate_review_file()

    print("\nPreschedule successfully generated.")
    print(f"\nFile: {path}")

    print(
        "\nReview and edit the JSON file before scheduling:"
        "\n- Proposed metadata"
        "\n- Publication dates and times"
        "\n- Video settings"
        "\n- Disclosure settings"
    )

    print(
        "\nExisting preschedule files have not been overwritten."
    )

    print(
        "\nThis operation is read-only. "
        "No YouTube videos have been modified."
    )


def display_execution_results(result: dict) -> None:
    """Display the outcome of each scheduling operation."""

    print("\nExecution summary:")

    summary = result.get("summary", {})

    if isinstance(summary, dict):
        for name, count in summary.items():
            print(f"  {name}: {count}")

    for item in result.get("results", []):
        if not isinstance(item, dict):
            continue

        print(f"\nVideo ID: {item.get('video_id')}")
        print(f"Status: {item.get('status')}")

        if item.get("message"):
            print(f"Message: {item['message']}")

        manual_actions = item.get("manual_actions", [])

        if manual_actions:
            print("Manual actions:")

            for action in manual_actions:
                print(f"  - {action}")


def execute_approved_plan(
    plan: dict,
    *,
    retry_failed: bool = False,
) -> None:
    """Confirm, execute, display results, and generate a report."""

    print("\n" + format_scheduling_summary(plan))

    if not plan.get("updates"):
        print("\nThere are no videos to schedule.")
        print("No YouTube updates were made.")
        return

    confirmation = input(
        '\nType SCHEDULE to authorize the YouTube updates: '
    ).strip()

    if not confirm_scheduling(confirmation):
        print("\nScheduling cancelled. No updates were made.")
        return

    print("\nStarting scheduling execution...")

    result = execute_scheduling_plan(
        plan,
        confirmation=confirmation,
        retry_failed=retry_failed,
    )

    display_execution_results(result)

    try:
        report_path = write_scheduling_report(plan, result)

        print("\nScheduling report generated:")
        print(report_path)

    except Exception as error:
        print("\nWARNING: CSV report generation failed.")
        print(f"Reason: {error}")
        print("The execution journal remains available.")


def _select_recovery_run(
    unfinished: list[dict],
) -> dict | None:
    """Let the user select an unfinished execution journal."""

    print("\nUnfinished scheduling runs were found.")

    for index, item in enumerate(unfinished, start=1):
        journal = item["journal"]
        videos = journal.get("videos", {})

        counts = {}

        for entry in videos.values():
            status = entry.get("status")
            counts[status] = counts.get(status, 0) + 1

        print(f"\n{index}. Run ID: {journal['run_id']}")
        print(f"   Created: {journal['created_at']}")
        print(f"   Channel ID: {journal['channel_id']}")
        print(f"   Journal: {item['path']}")

        print(
            "   Video states: "
            + ", ".join(
                f"{status}={count}"
                for status, count in sorted(counts.items())
            )
        )

    selection = input(
        "\nEnter the run number to resume, or press Enter to cancel: "
    ).strip()

    if not selection:
        return None

    if not selection.isdigit():
        print("\nInvalid selection.")
        return None

    index = int(selection)

    if index < 1 or index > len(unfinished):
        print("\nSelection is outside the available range.")
        return None

    return unfinished[index - 1]


def resume_scheduling_run(item: dict) -> None:
    """Resume a previous run using its original approved preschedule."""

    journal = item["journal"]
    journal_path = item["path"]

    print("\nPreparing recovery...")

    preschedule_path = find_matching_preschedule(journal)

    if preschedule_path is None:
        print(
            "\nRecovery cannot continue: "
            "the exact original preschedule was not found."
        )
        print(
            "Do not substitute a different preschedule. "
            "The journal fingerprint must match exactly."
        )
        return

    print("\nMatching preschedule found:")
    print(preschedule_path)

    print(
        "\nIMPORTANT: Open this exact file and review it."
        "\nDo not edit its contents during recovery."
        "\nChanging it would invalidate the execution journal."
    )

    input("\nPress Enter after reviewing the file...")

    review_confirmation = input(
        "\nType REVIEWED to confirm that you reviewed "
        "this exact preschedule: "
    ).strip()

    if review_confirmation != "REVIEWED":
        print("\nRecovery cancelled.")
        return

    print(
        "\nChecking journal integrity and validating "
        "the original plan against current YouTube data..."
    )

    plan = prepare_scheduling_run(
        journal=journal,
        preschedule_path=preschedule_path,
    )

    plan["journal_path"] = journal_path

    print("\nRecovery preflight completed.")

    retry_confirmation = input(
        "\nSome operations may have failed previously."
        "\nType RETRY to explicitly permit retrying failed "
        "or manual-action-required operations."
        "\nPress Enter to skip those operations: "
    ).strip()

    retry_failed = retry_confirmation == "RETRY"

    if retry_confirmation not in {"", "RETRY"}:
        print("\nInvalid response. Recovery cancelled.")
        return

    if retry_failed:
        print("\nExplicit retry permission received.")
    else:
        print(
            "\nPreviously failed or blocked operations "
            "will be skipped."
        )

    execute_approved_plan(
        plan,
        retry_failed=retry_failed,
    )


def schedule_videos_operation() -> None:
    """
    Validate an existing reviewed preschedule or recover an old run.

    This operation never generates a new preschedule.
    """

    unfinished = find_unfinished_journals()

    if unfinished:
        print(
            "\nAn unfinished scheduling run exists."
            "\nResolve it before starting a new scheduling run."
        )

        selected = _select_recovery_run(unfinished)

        if selected is None:
            print("\nNo recovery was started.")
            return

        resume_scheduling_run(selected)
        return

    print("\nSelect your reviewed preschedule.")

    preschedule_path = select_reviewed_preschedule()

    if preschedule_path is None:
        print("\nNo scheduling operation was started.")
        return

    print("\nSelected preschedule:")
    print(preschedule_path)

    review_confirmation = input(
        "\nConfirm that this is the exact file you reviewed "
        "and edited. Type REVIEWED: "
    ).strip()

    if review_confirmation != "REVIEWED":
        print("\nReview not confirmed. No scheduling started.")
        return

    print(
        "\nValidating your reviewed preschedule "
        "against current YouTube data..."
    )

    plan = prepare_scheduling_run(
        preschedule_path=preschedule_path,
    )

    print("\nPreflight validation completed.")

    execute_approved_plan(plan)


def display_menu() -> None:
    """Display the main application menu."""

    print("\n" + "=" * 48)
    print("          CURIOUSEE SCHEDULER")
    print("=" * 48)

    print("1. Prepare Preschedule")
    print("2. Schedule Videos")
    print("3. Set Scheduled Videos to 8:00 PM")
    print("0. Exit")

    print("=" * 48)


def main() -> None:
    """Run the application menu."""

    print("\nWelcome to Curiousee Scheduler.")

    while True:
        display_menu()

        choice = input(
            "\nSelect an operation: "
        ).strip()

        try:
            if choice == "1":
                prepare_preschedule_operation()

            elif choice == "2":
                schedule_videos_operation()

            elif choice == "3":
                set_scheduled_videos_to_8pm()

            elif choice == "0":
                print("\nExiting Curiousee Scheduler.")
                break

            else:
                print("\nInvalid selection. Choose 1, 2, 3, or 0.")

        except KeyboardInterrupt:
            print("\n\nOperation interrupted by the user.")

        except SchedulingPreflightError as error:
            print("\nScheduling preflight failed.")

            for message in error.errors:
                print(f"  - {message}")

            print("\nNo new scheduling updates were started.")

        except Exception as error:
            print("\nThe operation could not be completed.")
            print(f"Reason: {type(error).__name__}: {error}")

            print(
                "\nIf an execution was interrupted, "
                "its journal may allow safe recovery."
            )

        try:
            input(
                "\nPress Enter to return to the main menu..."
            )

        except KeyboardInterrupt:
            print("\nReturning to the main menu...")


if __name__ == "__main__":
    main()
