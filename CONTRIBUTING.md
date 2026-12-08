# Contributing

Thanks for trying the kit. The most useful thing you can send is what confused you or where it stopped.

## Report something

Open an issue with:

- Which helper (Build Radar or Talent Alpha), app, and setup or run step.
- What you typed, what the app said, and what you expected.
- The kit or plugin version, if you have it.

Please leave out anything personal: your profile file, your company's name if it matters to you, and any card that names a real company you would rather not post.

## Change something

- The recipes, front page, and Dot installer live here.
- Talent Alpha's code lives in its own repository, linked from the README. Build Radar's code ships inside the kit. For a change to how either plugin works, open an issue here first.
- Plain language, short sentences, no jargon without a one-clause explanation the first time.
- Line endings are LF. The repository's `.gitattributes` enforces that on commit.

By contributing you agree your contribution is licensed under the Apache License 2.0, the same as the rest of this repository.

## Add a routine to the menu

There are three ways in. Pick the first that fits.

**A repository that is already a plugin.** Add a `ROUTINE.json` at its root and build with `--add`:

```json
{
  "id": "my-kit",
  "name": "My Kit",
  "group": "Past applicants",
  "one_line": "What it gives the reader, in one sentence.",
  "decision": "The decision it helps with.",
  "cadence": "Weekly",
  "needs": ["What the user must have"],
  "status": "What has and has not been tested.",
  "kit": {"version": "1.0.0", "skills": {"setup": "my-kit-setup", "run": "my-kit"}, "include": ["skills", "agents"]},
  "schedule": {"trigger": "schedule", "suggested": "Monday morning", "saved_message": "The message a schedule sends."}
}
```

`python tools/build_kit.py --add ../my-kit`. Only files git tracks under `include` are copied. Nothing about the kit is written to this repository, so this also suits a kit that is not public. Set `schedule.trigger` to `folder` and name a `folder` for a routine that starts when a file lands.

**A kit with a public release ZIP.** Add an entry to `kit/catalog.json` with the same fields, and a `kit.source` of `{"type": "release_zip", "url", "sha256", "inner"}`.

**A new rule-based routine.** Add an entry to `kit/catalog.json`, `kit/skills/<id>/SKILL.md`, and its rules in `ROUTINES`, `ROUTINE_INPUT`, `FIELDS` and `DEFAULTS` in `kit/scripts/routines.py`. Add made-up rows to `kit/fixtures/` and a test that names the decision each row should get.

Then run `python -m pytest -q tests` and build. The build stops if two skills share a name. A routine must say what it could not judge instead of guessing, and must never send a message or change a system by itself.
