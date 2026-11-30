# User Manual

This manual explains how to use Curiousee Scheduler after installation
and Google OAuth setup.

The application has two separate operations:

1.  **Prepare Preschedule** --- retrieve current drafts and create an
    editable plan.
2.  **Schedule Videos** --- validate the reviewed plan and schedule the
    existing videos after explicit approval.

Do not skip the review stage.

## 1. Start the application

Open a terminal in the repository folder and run:

``` bash
uv run curiousee-scheduler
```

The main menu appears:

``` text
1. Prepare Preschedule
2. Schedule Videos
0. Exit
```

Choose an operation by entering its number.

## 2. Prepare a preschedule

Choose:

``` text
1. Prepare Preschedule
```

The application authenticates with Google, retrieves channel/video data,
identifies eligible drafts, and calculates proposed publication slots.

It creates a new file similar to:

``` text
data/preschedule_review_YYYYMMDD_HHMMSS.json
```

The operation is read-only: it does not modify YouTube videos.

### Review the generated JSON

Open the newly generated JSON file in a text editor or code editor.

Review each video's entry. Depending on the data available and the
current application version, the file contains information such as:

-   Permanent YouTube Video ID
-   Existing/original metadata
-   Proposed title and description
-   Tags and category
-   Proposed privacy and publication settings
-   Proposed publication date and time
-   Disclosure values
-   Validation/review information

The exact schema is defined by the generated file and the current
application version. Preserve the structure and data types when editing
it.

### Important editing rules

-   Preserve every `video_id`. It identifies the actual YouTube video.
-   Do not use titles as video identifiers.
-   Change only the values you intend to change.
-   Keep publication timestamps valid and timezone-aware.
-   Do not remove required fields.
-   Use valid JSON syntax: double quotes around property names and
    string values, commas between properties, and no trailing commas.
-   Save the file after editing.
-   Keep a backup of the reviewed file.

The application creates a new file rather than overwriting an existing
review file. This protects earlier manual edits.

## 3. Understand the publishing schedule

The default configuration is in:

``` text
config/publishing.json
```

The current default schedule is:

  Setting     Default
  ----------- --------------
  Timezone    `Asia/Dhaka`
  Monday      7:00 PM
  Wednesday   7:00 PM
  Friday      7:00 PM

The application proposes future slots and accounts for existing
scheduled videos.

You can change the default schedule in `config/publishing.json`. Always
review the actual dates and timezone in the generated preschedule before
approving it.

You can also manually edit proposed publication times in the preschedule
JSON.

## 4. Understand disclosure settings

Disclosure settings need careful review. AI assistance and YouTube's
altered or synthetic content disclosure are not interchangeable.

### AI assistance used

This is a record of whether AI tools were used in creating the video. It
is stored in the preschedule as user-provided information. It is not
itself a YouTube Data API disclosure field.

### Contains synthetic media

This maps to YouTube's `status.containsSyntheticMedia` property.

It concerns realistic altered or synthetic content that could mislead
viewers about real people, events, or places. The use of AI does not
automatically mean this must be `true`.

Review the content of each video and apply YouTube's current disclosure
criteria.

### Paid promotion

Paid-promotion disclosure must be checked and configured manually in
YouTube Studio. The application does not claim to set this through the
YouTube Data API.

Before or after scheduling, open the relevant videos in YouTube Studio
and verify the paid-promotion setting where applicable.

## 5. Schedule the reviewed videos

After saving your edited preschedule, launch the application again if
necessary:

``` bash
uv run curiousee-scheduler
```

Choose:

``` text
2. Schedule Videos
```

### 5.1 Select the exact reviewed file

The application lists existing review files, usually newest first.

Select the number corresponding to the exact JSON file you reviewed and
edited.

Do not automatically choose the newest file. If you have multiple files,
check their names and modification times and select the correct one.

### 5.2 Confirm your review

The application asks you to type:

``` text
REVIEWED
```

This confirms that you selected and reviewed the intended file.

### 5.3 Wait for live validation

The application validates the selected file against current YouTube
data.

Validation may check:

-   JSON structure and values
-   Channel identity
-   Video IDs and current draft status
-   Existing metadata and proposed changes
-   Publication timestamps and timezone
-   Duplicate or already scheduled videos
-   Existing scheduling journal state
-   Disclosure values and manual-action warnings

If validation fails, do not attempt to bypass it. Read the errors,
correct the JSON or resolve the issue, and run the operation again.

### 5.4 Review the final summary

The application displays a final summary before making changes.

Carefully check:

-   Channel name and channel ID
-   Number of videos
-   Every Video ID
-   Proposed title
-   Publication date and time
-   Timezone
-   Metadata changes
-   Disclosure values
-   Any manual actions or warnings

The summary is not yet authorization to update YouTube.

### 5.5 Authorize execution

Only when the summary is correct, type exactly:

``` text
SCHEDULE
```

This is the final authorization for the application to send YouTube
update requests.

If you do not want to proceed, press Enter or enter anything other than
`SCHEDULE` when prompted. The application should cancel without starting
the new scheduling updates.

## 6. What happens during execution?

For each planned video, the application:

1.  Checks the current video state.
2.  Records the operation in its execution journal.
3.  Updates the existing YouTube video through the official Data API.
4.  Verifies the result against YouTube.
5.  Records success or failure in the journal.

The application updates existing video resources. It does not upload
replacement files.

Scheduled videos should remain private until their scheduled publication
time. The application must not publish them immediately.

Do not close the terminal while execution is in progress.

## 7. Reports and execution journals

After execution, the application generates:

``` text
data/reports/scheduling_report.csv
```

Open this file in Excel, LibreOffice Calc, or another spreadsheet
application.

The report includes information such as:

-   Video ID
-   Original and final title
-   Scheduled date and time
-   Timezone
-   Disclosure verification information
-   Operation status
-   Errors, if any

Execution journals are stored in:

``` text
data/scheduling_runs/
```

They record the state of each scheduling operation and help the
application recover safely after an interruption.

Keep these files. Do not casually edit or delete journals.

## 8. Recovering an interrupted scheduling run

If a previous run did not finish, the application may detect an
unfinished execution journal when you choose **2. Schedule Videos**.

It will ask you to select the run to recover.

Recovery uses the original preschedule associated with that journal. The
application checks its fingerprint to ensure that the plan has not
changed.

Follow the application's instructions:

1.  Select the unfinished run.
2.  Locate and review the exact original preschedule it identifies.
3.  Do not edit that file during recovery.
4.  Type `REVIEWED` when asked.
5.  Allow the application to validate the plan against current YouTube
    data.
6.  Review the recovery summary.
7.  Type `RETRY` only if you explicitly authorize retrying failed or
    manual-action-required operations.
8.  Type `SCHEDULE` at the final confirmation prompt to authorize
    execution.

If you do not type `RETRY`, previously failed or blocked operations
should be skipped rather than automatically retried.

Never delete an unfinished journal to make the warning disappear.
Resolve the run or investigate it first.

## 9. Common situations

### I edited the JSON but cannot find my changes

Make sure you selected the same file you edited. The application can
generate multiple review files, and each has a different timestamp.

### The application says a video is no longer a draft

Check the video's current status in YouTube Studio. Do not force the
update. The validation protects against modifying a video whose state
has changed since the plan was prepared.

### A video is already scheduled

The application may classify it as already scheduled or skip it,
depending on the execution state. Verify its publication time in YouTube
Studio.

### The application reports a failed operation

Read the error in the terminal, CSV report, and execution journal. Do
not repeatedly run the operation without understanding the failure. Use
the recovery flow when appropriate.

### Paid promotion is marked as a manual action

This is expected. Verify and configure the relevant paid-promotion
disclosure in YouTube Studio.

### The application asks for Google authorization again

Complete the OAuth flow with the correct Google account. If the app is
in OAuth Testing mode, refresh-token expiration may require
authorization again.

## 10. Safe operating checklist

Before every scheduling run:

-   [ ] Run the application from the project directory.
-   [ ] Prepare a fresh preschedule when you want to plan from current
    YouTube data.
-   [ ] Keep existing review files; do not overwrite manual edits.
-   [ ] Review the exact JSON file you intend to use.
-   [ ] Preserve all Video IDs.
-   [ ] Check every title and proposed publication time.
-   [ ] Check the timezone.
-   [ ] Review synthetic-media disclosure per video.
-   [ ] Plan to verify paid-promotion disclosure manually in YouTube
    Studio.
-   [ ] Select the correct review file in Option 2.
-   [ ] Type `REVIEWED` only after checking the file.
-   [ ] Read the complete final summary.
-   [ ] Type `SCHEDULE` only when you authorize the displayed
    operations.

## 11. Back up important data

Back up these items regularly:

``` text
config/publishing.json
data/preschedule*.json
data/scheduling_runs/
data/reports/
```

Keep OAuth credentials and tokens private. Do not upload the `secrets/`
directory to GitHub or include it in backups shared with other people.

## 12. Run tests after code updates

After updating the application, run:

``` bash
uv sync
uv run python -m unittest discover -s tests -v
```

Resolve test failures before using the updated application to schedule
videos.
