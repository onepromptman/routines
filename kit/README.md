# OnePromptMan routines

One package with a menu of recruiting routines: saved tasks an assistant runs on a schedule, or when a file lands in a folder, without anyone typing a prompt.

Upload the ZIP as a plugin in the Claude desktop app, start a task in a new empty folder, and type `show the routines menu`. Pick a routine and it walks you through a demo on made-up data, setup, a first run, and a schedule plan. For ChatGPT Dot or another assistant with a computer, see [START-HERE.md](START-HERE.md).

Four routines are built in and read an export from your applicant tracking system (ATS): Follow-Up Queue, Scorecard Chaser, Offer Watch and Req Health. Whole kits can be packaged beside them under `kits/`, unchanged; the public build carries Talent Alpha and Build Radar.

It needs Python 3.10 or later. It never sends a message or changes your ATS: it ranks what needs attention by rules you set, and a person acts on each item. The built-in routines have been tested on made-up data only.

If you already have one of the packaged kits installed as its own plugin, turn that one off while you use this package. Otherwise each of its skills appears twice.

Source, license and issues: https://github.com/onepromptman/routines
