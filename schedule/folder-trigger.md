# Start a routine when a file lands in a folder

**New. Tested by script only.** No scheduled run has used this yet.

Some routines start from an event, not the clock: a notes file is saved, an export arrives.
Assistants that run on a schedule cannot wait on a folder, so the package turns the folder
into a checklist. A schedule looks at it often, and the routine runs only for files it has
not handled.

## How it works

```sh
python3 scripts/routines.py watch --root <workspace> --folder <folder>
python3 scripts/routines.py watch --root <workspace> --folder <folder> --done <file> --result <output path>
```

The first line lists the files in `<workspace>/<folder>` that are not handled yet. The second
records one as handled. Files are told apart by their contents, so a renamed copy is not
processed twice and an edited file is treated as new. The record is in `<workspace>/state/`.

## Rules for a routine that uses it

- Handle one file at a time, and record it only after its result passes the routine's own checks.
- Leave a failed file unrecorded and name the reason, so the next check tries it again.
- When nothing is new, say so and stop. Do not rerun old files.
- Use one schedule per folder, so two runs never work on the same file.

## How often

Hourly on working days suits most cases. A check with nothing new is short. The saved message
for a routine that uses a folder is in its menu entry: `python3 scripts/routines.py menu --json`,
under `schedule.saved_message`.
