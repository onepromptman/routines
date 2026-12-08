# Start here

This package holds a menu of scheduled recruiting routines and the setup for each one.

## In Claude (desktop app)

1. Go to **Customize > Plugins > Add > Upload plugin** and pick `OnePromptMan-routines.zip` as downloaded.
2. Start a Cowork task in a new, empty folder.
3. Type `show the routines menu`.

If you already have Talent Alpha, Build Radar or another packaged kit installed as its own
plugin, turn that one off first. Otherwise each of its skills appears twice.

## In ChatGPT Dot, or any assistant with a computer

Attach `OnePromptMan-routines.zip` and paste this:

```text
Unzip the attached OnePromptMan routines package on your computer and read
START-HERE.md and skills/routines/SKILL.md inside it. Check that Python 3.10
or later is available. Then run scripts/routines.py menu and show me the menu
exactly as it prints. Wait for me to pick.

For what I pick, follow skills/routines/SKILL.md step by step: offer the demo
on made-up data, then ask me the setup questions one at a time, show me the
settings before saving them, and run once so I can check the result. Show me
a schedule plan and wait for my yes before saving any schedule.

Never send a message or change anything in my ATS. Keep candidate data in
the workspace folder. If something is missing or blocked, name it and stop.
```

## What you get

Run `python3 scripts/routines.py menu` to see what this copy holds. Four routines are built
into the package and read an export from your applicant tracking system (ATS):

- **Follow-Up Queue.** Who is waiting, on whom, and what to do about it today.
- **Scorecard Chaser.** Which interview feedback is missing and which debriefs are at risk.
- **Offer Watch.** Offers stuck, unanswered, about to expire, or accepted and gone quiet.
- **Req Health.** One line per role, weekly: blocked, backed up, going quiet, stalled, thin or close to a hire.

Whole kits can be packaged beside them, unchanged, under `kits/`. The public build carries
**Talent Alpha** and **Build Radar**. Each kit keeps its own setup and its own skills; the
menu hands you to them. `python3 scripts/routines.py doctor` checks that every packaged file
is present and unchanged.

## What it does not do

It does not send messages, change your ATS, or decide who gets hired. It ranks follow-ups by
fixed rules you set, and a person acts on each one. The four ATS routines have been tested on
made-up data only, and no packaged kit has been run from this package yet.
