"""Checks for the menu, setup helpers and the three ATS follow-up routines."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
KIT = REPO / "kit"
CLI = KIT / "scripts" / "routines.py"
ALL = "follow-up-queue,scorecard-chaser,offer-watch"
NOW = "2026-12-07T09:00"


def cli(*args, ok=True):
    done = subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True)
    assert (done.returncode == 0) == ok, done.stderr or done.stdout
    return done


@pytest.fixture
def demo(tmp_path):
    cli("init", "--root", tmp_path, "--routines", ALL, "--demo")
    return tmp_path


def run(root, routine, now=NOW):
    cli("run", routine, "--root", root, "--now", now)
    return json.loads((root / "runs" / now[:10] / f"{routine}.json").read_text())


def decisions(result):
    return {e["candidate"]: (e["tier"], e["decision"]) for e in result["items"]}


def test_catalog_entries_are_complete_and_bundled_ones_have_a_skill():
    catalog = json.loads((KIT / "catalog.json").read_text())
    ids = [r["id"] for r in catalog["routines"]]
    assert len(ids) == len(set(ids))
    for routine in catalog["routines"]:
        for field in ("name", "group", "one_line", "decision", "cadence", "needs", "status", "bundled"):
            assert routine.get(field) not in (None, "", []), (routine["id"], field)
        if routine["bundled"]:
            skill = KIT / "skills" / routine["skill"] / "SKILL.md"
            assert skill.is_file(), skill
            assert cli("run", "--help").stdout.count(routine["id"])
        else:
            assert (REPO / routine["guide"]).is_file()
    assert catalog["kit_version"] == json.loads((KIT / ".claude-plugin/plugin.json").read_text())["version"]


def test_menu_lists_every_routine():
    out = cli("menu").stdout
    for name in ("Follow-Up Queue", "Scorecard Chaser", "Offer Watch", "Talent Alpha", "Build Radar"):
        assert name in out


def test_inspect_suggests_the_mapping_and_lists_stages():
    report = json.loads(cli("inspect", "--file", KIT / "fixtures/applications.csv").stdout)
    assert report["looks_like"] == "applications"
    assert report["suggested"]["applications"]["required_not_found"] == []
    assert report["stage_values"]["Recruiter Screen"] == 2


def test_follow_up_queue_decisions(demo):
    result = run(demo, "follow-up-queue")
    got = decisions(result)
    assert got["Tobias Wren"] == ("Now", "Overdue with you: advance or decline")
    assert got["Jonah Petrakis"][0] == "Now" and "Escalate: Priya Shah" in got["Jonah Petrakis"][1]
    assert got["Ines Calloway"] == ("Today", "Chase Priya Shah")
    assert got["Felix Arnaud"][0] == "Now" and "close out" in got["Felix Arnaud"][1]
    assert got["Lucia Marchetti"] == ("Today", "Nudge the candidate")
    assert got["Caleb Stroud"] == ("Watch", "Due today")
    # Recent candidate activity resets the clock even though the stage is old.
    assert "Noor Haddad" not in got and "Mara Ellison" not in got
    assert "Emil Varga" not in got and result["counts"]["closed_skipped"] == 1
    # A missing date is never counted as on track.
    assert [u["candidate"] for u in result["unknown"]] == ["Bianca Thorne"]
    assert "Portfolio Review" in result["warnings"][0]
    assert result["items"][0]["tier"] == "Now"


def test_scorecard_chaser_decisions(demo):
    result = run(demo, "scorecard-chaser")
    by_owner = {e["owner"]: e for e in result["items"]}
    assert by_owner["Greta Holm"]["tier"] == "Now" and "Debrief in 6 hours" in by_owner["Greta Holm"]["reason"]
    assert by_owner["Lena Fischer"]["tier"] == "Today"
    assert by_owner["Marco Reyes"]["tier"] == "Watch"  # 17 hours old, due at 24
    debriefs = {d["candidate"]: d for d in result["debriefs"]}
    assert debriefs["Ines Calloway"]["submitted"] == 2 and not debriefs["Ines Calloway"]["ready"]
    assert debriefs["Felix Arnaud"]["ready"]  # the cancelled interview is not expected feedback
    assert not debriefs["Jonah Petrakis"]["ready"] and debriefs["Jonah Petrakis"]["unknown"] == 1
    assert result["counts"]["upcoming_interviews"] == 1


def test_offer_watch_decisions(demo):
    result = run(demo, "offer-watch")
    got = decisions(result)
    assert got["Aya Nakamura"] == ("Now", "Chase Helen Voss for approval")
    assert got["Camille Roux"] == ("Now", "Call the candidate today")
    assert got["Theo Baptiste"] == ("Today", "Check in with the candidate")
    assert got["Elias Brandt"] == ("Now", "Send a keep-warm note before the start date")
    for quiet in ("Dmitri Sokolov", "Wanjiru Kimani", "Rosa Delgado", "Kofi Mensah"):
        assert quiet not in got
    assert [u["candidate"] for u in result["unknown"]] == ["Yara Haddad"]


def test_history_carries_between_runs_and_done_and_snooze_hide_items(demo):
    first = run(demo, "follow-up-queue")
    key = next(e["key"] for e in first["items"] if e["candidate"] == "Tobias Wren")
    cli("mark", "--root", demo, "--routine", "follow-up-queue", "--key", key, "--done")
    second = run(demo, "follow-up-queue", "2026-12-08T09:00")
    assert "Tobias Wren" not in decisions(second) and second["hidden"]["marked_done"] == 1
    felix = next(e for e in second["items"] if e["candidate"] == "Felix Arnaud")
    assert felix["first_seen"] == "2026-12-07" and felix["runs_on_list"] == 2
    # Same day rerun does not inflate the count.
    again = run(demo, "follow-up-queue", "2026-12-08T11:00")
    assert next(e for e in again["items"] if e["candidate"] == "Felix Arnaud")["runs_on_list"] == 2


def test_resolved_items_clear_when_the_export_changes(demo):
    run(demo, "follow-up-queue")
    export = demo / "inbox" / "applications.csv"
    export.write_text(export.read_text().replace("A-1002,Tobias Wren,Senior Backend Engineer,Application Review,2026-11-24",
                                                 "A-1002,Tobias Wren,Senior Backend Engineer,Recruiter Screen,2026-12-07"))
    result = run(demo, "follow-up-queue")
    assert "Tobias Wren" not in decisions(result) and result["cleared_since_last_run"] == 1


def test_mask_names_keeps_names_out_of_outputs(demo):
    profile = json.loads((demo / "routines-profile.json").read_text())
    profile["mask_names"] = True
    (demo / "routines-profile.json").write_text(json.dumps(profile))
    run(demo, "offer-watch")
    text = (demo / "runs/2026-12-07/offer-watch.md").read_text() + (demo / "runs/2026-12-07/offer-watch.html").read_text()
    assert "Camille Roux" not in text and "Candidate O-3003" in text


def test_blockers_stop_with_a_plain_message(tmp_path):
    assert "Run setup" in cli("run", "offer-watch", "--root", tmp_path, ok=False).stderr
    cli("init", "--root", tmp_path, "--routines", "offer-watch")
    assert "Export not found" in cli("run", "offer-watch", "--root", tmp_path, ok=False).stderr
    (tmp_path / "inbox/offers.csv").write_text("Offer ID,Who\nO-1,X\n")
    assert "missing mapped columns" in cli("run", "offer-watch", "--root", tmp_path, ok=False).stderr
    cli("check", "--root", tmp_path, ok=False)


def test_init_keeps_an_existing_profile(demo):
    profile = json.loads((demo / "routines-profile.json").read_text())
    profile["offer_watch"]["response_days"] = 9
    (demo / "routines-profile.json").write_text(json.dumps(profile))
    cli("init", "--root", demo, "--routines", "offer-watch")
    assert json.loads((demo / "routines-profile.json").read_text())["offer_watch"]["response_days"] == 9
