# Run the ATS follow-up routines on a schedule

**New. Tested on made-up data only.** No live ATS export, Dot run or schedule has been checked
for these four routines yet.

Follow-Up Queue, Scorecard Chaser, Offer Watch and Req Health read an export from your applicant tracking
system (ATS) and write a ranked list of who to follow up with and why. Set them up from the
menu first: see [Start here](../kit/START-HERE.md).

## The one thing a schedule needs

A fresh export in the workspace `inbox/` folder before each run. There are two ways to get it there.

- **You save it.** Schedule the report in your ATS to export each morning, and save it over
  the file in `inbox/`. The routine flags an export older than two days.
- **The assistant fetches it.** If your assistant has a read-only ATS connector, setup can
  approve it to write the export itself before each run. It must never change anything in the ATS.

Without one of these, a scheduled run repeats yesterday's list.

## Saved message

Pick weekday mornings in your own time zone. Use one schedule for the daily three so they do not
write to the same history at once. Req Health is weekly: give it its own Monday schedule with
the same message, naming only `skills/req-health/SKILL.md`.

```text
Run the OnePromptMan ATS follow-up routines using the installed package and
the saved workspace at <absolute workspace path>. Read skills/follow-up-queue/SKILL.md,
skills/scorecard-chaser/SKILL.md and skills/offer-watch/SKILL.md in the package
and run each routine listed in routines-profile.json, one at a time.

If setup approved a read-only ATS connector, refresh the exports in inbox/
first. Otherwise use the files that are there. Run scripts/routines.py for
each routine and report its tiers, decisions and reasons as written. Show
every warning, old-export notice and "could not judge" entry.

If the workspace, package, profile or an export is missing, name the blocker
for that routine, skip it and continue with the others. Do not ask questions.
Give one summary with the Now and Today counts per routine and the file paths.
Do not send messages, contact anyone or change anything in the ATS.
```

## First-run check

1. Run each routine once by hand and compare three items with the ATS.
2. Run it again the same day. The list should be the same and "on this list since" should not change.
3. Mark one item done and run again. It should be hidden and counted under "marked done".
4. Save a newer export where one candidate has moved stage. That item should leave the list
   and count under "cleared since last run".

## Change the settings

Say `show the routines menu` and pick the routine again. Setup keeps the saved profile and
history and only changes what you ask for.
