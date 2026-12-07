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

1. Add an entry to `kit/catalog.json`. The menu prints from that file.
2. If it ships in the package, add `kit/skills/<id>/SKILL.md` and register its rules in `ROUTINES`, `ROUTINE_INPUT`, `FIELDS` and `DEFAULTS` in `kit/scripts/routines.py`. If it installs from somewhere else, set `bundled` to false and give `install` and `guide`.
3. Add made-up rows to `kit/fixtures/` and a test in `tests/test_routines.py` that names the decision each row should get.
4. Run `python -m pytest -q tests` and `python tools/build_kit.py`.

A routine must say what it could not judge instead of guessing, and must never send a message or change a system by itself.
