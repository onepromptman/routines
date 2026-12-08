"""Checks for the menu, setup helpers and the three ATS follow-up routines."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
KIT = REPO / "kit"
CLI = KIT / "scripts" / "routines.py"
ALL = "follow-up-queue,scorecard-chaser,offer-watch,req-health"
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


def test_catalog_entries_are_complete():
    catalog = json.loads((KIT / "catalog.json").read_text())
    ids = [r["id"] for r in catalog["routines"]]
    assert len(ids) == len(set(ids))
    for routine in catalog["routines"]:
        for field in ("name", "group", "one_line", "decision", "cadence", "needs", "status"):
            assert routine.get(field) not in (None, "", []), (routine["id"], field)
        assert (REPO / routine["schedule_guide"]).is_file()
        if "kit" in routine:
            assert set(routine["kit"]["skills"]) == {"setup", "run"}
            assert len(routine["kit"]["source"]["sha256"]) == 64
        else:
            assert (KIT / "skills" / routine["id"] / "SKILL.md").is_file()
            assert cli("run", "--help").stdout.count(routine["id"])
    assert catalog["kit_version"] == json.loads((KIT / ".claude-plugin/plugin.json").read_text())["version"]


def test_menu_lists_every_routine():
    out = cli("menu").stdout
    for name in ("Follow-Up Queue", "Scorecard Chaser", "Offer Watch", "Req Health", "Talent Alpha", "Build Radar"):
        assert name in out
    # From a checkout nothing is packaged yet, and the menu says so.
    assert "Talent Alpha (Daily, not in this build)" in out


def test_inspect_suggests_the_mapping_and_lists_stages():
    report = json.loads(cli("inspect", "--file", KIT / "fixtures/applications.csv").stdout)
    assert report["looks_like"] == "applications"
    assert report["suggested"]["applications"]["required_not_found"] == []
    assert report["stage_values"]["Recruiter Screen"] == 3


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
    assert "Emil Varga" not in got and result["counts"]["closed_skipped"] == 2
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


def test_req_health_gives_one_decision_per_role(demo):
    result = run(demo, "req-health")
    got = decisions(result)  # keyed by role
    assert got["Senior Backend Engineer"] == ("Now", "Unblock Priya Shah")
    assert got["Product Designer"][0] == "Today" and "going quiet" in got["Product Designer"][1]
    assert got["Data Analyst"] == ("Today", "Thin pipeline: source more")
    assert got["Support Lead"][0] == "Now" and got["Support Lead"][1].startswith("Stalled")
    # A role with only closed applications is never called empty-and-urgent.
    assert got["Office Manager"] == ("Watch", "No active candidates: confirm the role is still open")
    assert result["counts"]["roles"] == 5 and "cannot show whether a role is open" in result["warnings"][0]
    # It reads the same export and settings as the Follow-Up Queue, and keeps its own history.
    assert (demo / "state" / "req-health.json").is_file()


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


# ---------------------------------------------------------------- packaging whole kits

def make_kit(tmp_path, kit_id="demo-kit", skill="demo-kit"):
    repo = tmp_path / kit_id
    (repo / "skills" / skill).mkdir(parents=True)
    (repo / "skills" / f"{skill}-setup").mkdir()
    (repo / "agents").mkdir()
    (repo / "skills" / skill / "SKILL.md").write_text(f"---\nname: {skill}\ndescription: Run the demo kit.\n---\nBody.\n")
    (repo / "skills" / f"{skill}-setup" / "SKILL.md").write_text(f"---\nname: {skill}-setup\ndescription: Set it up.\n---\nBody.\n")
    (repo / "agents" / "critic.md").write_text("---\nname: critic\ntools: Read\n---\nRefute it.\n")
    (repo / "private-notes.md").write_text("not part of the kit")
    (repo / "skills" / skill / "untracked.txt").write_text("never committed")
    (repo / "ROUTINE.json").write_text(json.dumps({
        "id": kit_id, "name": "Demo Kit", "group": "Demo", "one_line": "A demo.", "decision": "None.",
        "cadence": "Weekly", "needs": ["Nothing"], "status": "Test only.",
        "kit": {"version": "0.0.1", "skills": {"setup": f"{skill}-setup", "run": skill}, "include": ["skills", "agents"]},
        "schedule": {"trigger": "folder", "folder": "drop", "saved_message": "Check the folder."}}))
    git = ["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(git + ["add", "ROUTINE.json", "agents", "private-notes.md",
                          f"skills/{skill}/SKILL.md", f"skills/{skill}-setup/SKILL.md"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "kit"], check=True)
    return repo


def build_kit(tmp_path, *repos, ok=True):
    out = tmp_path / "out.zip"
    args = [sys.executable, str(REPO / "tools/build_kit.py"), "--skip-release", "--out", str(out)]
    for repo in repos:
        args += ["--add", str(repo)]
    done = subprocess.run(args, capture_output=True, text=True)
    assert (done.returncode == 0) == ok, done.stderr or done.stdout
    return out, done


def unzip(archive, tmp_path):
    import zipfile
    target = tmp_path / "unzipped"
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    return target


def test_a_repository_with_a_manifest_is_packaged_whole(tmp_path):
    archive, _ = build_kit(tmp_path, make_kit(tmp_path))
    pkg = unzip(archive, tmp_path)
    script = pkg / "scripts" / "routines.py"
    # The kit's own files are unchanged and only tracked, included files came along.
    assert (pkg / "kits/demo-kit/skills/demo-kit/SKILL.md").read_text().endswith("Body.\n")
    assert not (pkg / "kits/demo-kit/private-notes.md").exists()
    assert not (pkg / "kits/demo-kit/skills/demo-kit/untracked.txt").exists()
    # One thin skill per kit skill, pointing into the kit, with the original description.
    thin = (pkg / "skills/demo-kit/SKILL.md").read_text()
    assert "description: Run the demo kit." in thin and "kits/demo-kit" in thin
    assert "onepromptman-routines:demo-kit-critic" in thin
    assert "name: demo-kit-critic" in (pkg / "agents/demo-kit-critic.md").read_text()
    menu = json.loads(subprocess.run([sys.executable, str(script), "menu", "--json"],
                                     capture_output=True, text=True, check=True).stdout)
    entry = next(r for r in menu["routines"] if r["id"] == "demo-kit")
    assert entry["where"] == "kit" and entry["setup_skill"] == "demo-kit-setup"
    assert len(entry["kit"]["source"]["commit"]) == 40
    # Release kits were skipped, so the menu says so instead of pretending.
    assert next(r for r in menu["routines"] if r["id"] == "talent-alpha")["where"] == "not in this build"
    # doctor passes, then names a changed file.
    assert subprocess.run([sys.executable, str(script), "doctor"]).returncode == 0
    (pkg / "kits/demo-kit/agents/critic.md").write_text("tampered")
    broken = subprocess.run([sys.executable, str(script), "doctor"], capture_output=True, text=True)
    assert broken.returncode == 1 and "kits/demo-kit/agents/critic.md" in broken.stdout


def test_the_build_is_repeatable(tmp_path):
    repo = make_kit(tmp_path)
    first, _ = build_kit(tmp_path, repo)
    data = first.read_bytes()
    second, _ = build_kit(tmp_path, repo)
    assert second.read_bytes() == data


def test_the_build_stops_on_a_name_clash_or_a_missing_manifest(tmp_path):
    clash = make_kit(tmp_path, kit_id="clash-kit", skill="offer-watch")
    _, done = build_kit(tmp_path, clash, ok=False)
    assert "Two skills are named `offer-watch`" in done.stderr
    empty = tmp_path / "empty"
    empty.mkdir()
    _, done = build_kit(tmp_path, empty, ok=False)
    assert "no ROUTINE.json" in done.stderr


def test_folder_trigger_lists_new_files_once(tmp_path):
    (tmp_path / "drop").mkdir()
    (tmp_path / "drop" / "a.txt").write_text("first")
    watch = lambda *extra: json.loads(cli("watch", "--root", tmp_path, "--folder", "drop", *extra).stdout)
    assert watch()["new"] == ["a.txt"]
    assert watch("--done", "a.txt", "--result", "out/a.md") == {"folder": str(tmp_path / "drop"), "new": [], "handled": 1}
    (tmp_path / "drop" / "a-copy.txt").write_text("first")   # same contents: not new
    (tmp_path / "drop" / "b.txt").write_text("second")
    assert watch()["new"] == ["b.txt"]
    (tmp_path / "drop" / "a.txt").write_text("first, edited")  # edited: new again
    assert watch()["new"] == ["a.txt", "b.txt"]
    cli("watch", "--root", tmp_path, "--folder", "drop", "--done", "missing.txt", ok=False)
