# Changelog

All notable changes to this repository are documented here. The plugins in the kit keep their own changelogs.

## [Unreleased]

The sourcing-platform handoff ships with the next Talent Alpha kit.

### Added

- ChatGPT Dot cloud scheduling for both helpers, with a pinned installer and a first-time setup prompt.
- Talent Alpha role-specific profiles, state, and output instructions for one shared Dot schedule or separate role schedules.
- ChatGPT desktop recipes with Windows scheduled-run results, and Dot cloud file reuse results.

### Changed

- The front page links to Dot and Claude Cowork setup before the sample cards.
- The installer checks required kit files when reusing an install and handles overlapping setup calls.
- Scheduled checks report blocked sources and partial outputs. Claude desktop recipes describe the permissions each routine needs.

## [Unreleased]

### Added

- `kit/`: one package with a menu. `show the routines menu` lists every routine from `kit/catalog.json` and walks through setup, a first run and a schedule plan.
- Three ATS follow-up routines, tested on made-up data only: Follow-Up Queue, Scorecard Chaser and Offer Watch. One standard-library script applies fixed rules to an ATS export and keeps a history between runs.
- `schedule/ats-follow-up.md`, `tools/build_kit.py`, tests and a CI check.
- Whole kits in the package. `tools/build_kit.py` unpacks each kit unchanged under `kits/<id>/`, writes one thin skill per kit skill that points into it, copies its agents as `<id>-<agent>`, and records every file's SHA-256 in `kit-lock.json`. `routines.py doctor` checks them.
- Talent Alpha 1.5.0 and Build Radar 2.0.0 are packaged from the v0.2.0 release ZIP. Not yet run from this package.
- `--add <repository>` packages any repository that has a `ROUTINE.json` at its root, without writing anything about it to this repository.
- Req Health, a fourth built-in routine: one decision per role, weekly, from the same applications export as the Follow-Up Queue. Tested on made-up data only.
- `kit/README.md` and an icon, so the package passes `claude plugin validate` for the directory.
- A folder trigger: `routines.py watch` lists files not handled yet, for routines that start from an event. See `schedule/folder-trigger.md`.

### Unchanged

- The v0.2.0 kit and `schedule/setup-dot.py` still work as before.

## [0.2.0] - 2026-11-11

### Added

- Front-page README with the kit download and three steps.
- Apache License 2.0, NOTICE, SECURITY.md, CONTRIBUTING.md and this changelog.
- Sample cards in `docs/`, made from fictional companies.

### Changed

- The scheduling recipes moved under `schedule/`.
- Recipes name the kit's plugin versions: Build Radar 2.0.0 and Talent Alpha 1.5.0.
- The Build Radar recipe installs from the kit instead of a repository link.
- Talent Alpha's schedule is labeled "Not yet proven" everywhere, with the same wording.
- Front page: the two files to upload are named, setup says to make and pick a folder, and "You need" lists the paid plan, web search and the website setting.
- The Talent Alpha sample card is captioned: it shows filed notices, while the kit's helper uses web search.
- The schedule page says it is optional and needs Python and the Code tab.

## [0.1.0] - 2026-11-10

### Added

- Scheduled task recipes for Build Radar (tested once on 2026-11-09) and Talent Alpha (not yet proven).
- Tester section pointing to the kit on the Releases page.
