#!/usr/bin/env python3
"""Build dist/OnePromptMan-routines.zip: the menu, the native routines and whole kits.

A kit is another plugin (skills, agents, scripts) packaged unchanged under kits/<id>/.
Two ways in:

  1. A catalog entry in kit/catalog.json whose `kit.source` names a release ZIP and its
     SHA-256. Fetched, checked and unpacked at build time.
  2. A repository with a ROUTINE.json at its root, passed with --add. Only files git
     tracks are copied. Use this for kits that are not public: nothing about them is
     written to this repository, only to the ZIP you build.

For each kit the build writes a thin skill per kit skill (same name and description, it
points into kits/<id>/), copies its agents as <id>-<agent>, and records every file's
SHA-256 in kit-lock.json so `routines.py doctor` can check the package later.

  python tools/build_kit.py                      # public kits only
  python tools/build_kit.py --add ../some-kit    # plus a local repository
  python tools/build_kit.py --skip-release       # native routines only, no network
"""

import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

REPO = Path(__file__).resolve().parent.parent
PLUGIN = "onepromptman-routines"
REQUIRED = ("id", "name", "group", "one_line", "decision", "cadence", "needs", "status", "kit")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


class BuildError(Exception):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe(member):
    path = Path(member)
    return not path.is_absolute() and ".." not in path.parts and "__pycache__" not in path.parts


def wanted(member, include):
    top = member.split("/")[0]
    return safe(member) and (any(member == i or member.startswith(i.rstrip("/") + "/") for i in include)
                             or ("/" not in member and top.upper().startswith(("LICENSE", "NOTICE"))))


def release_bytes(source, archive, cache):
    if archive:
        data = Path(archive).read_bytes()
    else:
        cached = cache / f"{source['sha256']}.zip"
        if not cached.is_file():
            cache.mkdir(parents=True, exist_ok=True)
            with urlopen(source["url"], timeout=120) as response:
                cached.write_bytes(response.read())
        data = cached.read_bytes()
    if digest(data) != source["sha256"]:
        raise BuildError(f"Checksum mismatch for {source['url']}")
    return data


def unpack_release(entry, target, archive, cache):
    source = entry["kit"]["source"]
    with ZipFile(io.BytesIO(release_bytes(source, archive, cache))) as outer:
        with ZipFile(io.BytesIO(outer.read(source["inner"]))) as inner:
            for member in inner.namelist():
                if not member.endswith("/") and wanted(member, entry["kit"]["include"]):
                    out = target / member
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(inner.read(member))


def unpack_repo(repo, entry, target):
    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout
    for member in git("ls-files").splitlines():
        if wanted(member, entry["kit"]["include"]) and (repo / member).is_file():
            out = target / member
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(repo / member, out)
    entry["kit"]["source"] = {"type": "repo", "name": repo.name, "commit": git("rev-parse", "HEAD").strip(),
                              "uncommitted_changes": bool(git("status", "--porcelain").strip())}


def frontmatter(text, path):
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise BuildError(f"{path} has no frontmatter")
    name = re.search(r"^name:\s*(\S+)\s*$", match.group(1), re.M)
    if not name or not NAME.match(name.group(1)):
        raise BuildError(f"{path} has no usable name")
    return match.group(1), name.group(1)


def wrapper(head, skill, entry, siblings, agents):
    kit, version = entry["id"], entry["kit"].get("version", "")
    agent_lines = "\n".join(f"   - `{kit}:{a}` is `{PLUGIN}:{kit}-{a}`; its brief is `KIT/agents/{a}.md`."
                            for a in agents) or "   - This kit has no agents."
    return f"""---
{head}
---

# {skill} · packaged in OnePromptMan routines

This skill ships inside the routines package as part of the kit `{kit}` {version}. The kit's
own files are unchanged. This page only says where they are.

1. The kit's root is `${{CLAUDE_PLUGIN_ROOT}}/kits/{kit}` in Claude, or `kits/{kit}` inside the
   unzipped package anywhere else. Call it KIT.
2. Read `KIT/skills/{skill}/SKILL.md` and follow it in full. It is the instruction.
3. Wherever that file, or a file it points to, says `${{CLAUDE_PLUGIN_ROOT}}`, "the plugin
   root", or gives a path that starts at the kit's top level, resolve it inside KIT.
4. Agents the kit names:
{agent_lines}
   If the packaged agent is not available, run a subagent with the full text of the brief
   and the inputs the kit names, keeping the tools and model in the brief's header. If you
   cannot run a separate agent, say so and stop at any step the kit gives to an independent
   checker. Do not check your own work in its place.
5. Other skills the kit names are in this package under the same names: {", ".join(siblings) or "none"}.
6. To come back to the menu or plan a schedule, use the `routines` skill.
"""


def stage(staging, adds, archive, skip_release, cache):
    shutil.copytree(REPO / "kit", staging, ignore=shutil.ignore_patterns("__pycache__"))
    catalog = json.loads((staging / "catalog.json").read_text(encoding="utf-8"))
    kits = []
    for entry in catalog["routines"]:
        source = entry.get("kit", {}).get("source", {})
        if source.get("type") == "release_zip" and not skip_release:
            unpack_release(entry, staging / "kits" / entry["id"], archive, cache)
            kits.append(entry)
    ids = {r["id"] for r in catalog["routines"]}
    for repo in adds:
        repo = Path(repo).resolve()
        manifest = repo / "ROUTINE.json"
        if not manifest.is_file():
            raise BuildError(f"{repo} has no ROUTINE.json")
        entry = json.loads(manifest.read_text(encoding="utf-8"))
        missing = [f for f in REQUIRED if entry.get(f) in (None, "", [])]
        if missing or not NAME.match(str(entry.get("id", ""))):
            raise BuildError(f"{manifest}: missing or bad fields: {', '.join(missing) or 'id'}")
        if entry["id"] in ids:
            raise BuildError(f"{manifest}: the id {entry['id']} is already in the catalog")
        ids.add(entry["id"])
        unpack_repo(repo, entry, staging / "kits" / entry["id"])
        catalog["routines"].append(entry)
        kits.append(entry)

    lock = {"kits": {}}
    taken = {p.name for p in (staging / "skills").iterdir()}
    for entry in kits:
        root = staging / "kits" / entry["id"]
        skills = sorted(p.parent.name for p in root.glob("skills/*/SKILL.md"))
        agents = sorted(p.stem for p in root.glob("agents/*.md"))
        for role, skill in entry["kit"]["skills"].items():
            if skill not in skills:
                raise BuildError(f"{entry['id']}: its {role} skill `{skill}` is not in the kit")
        for skill in skills:
            if skill in taken:
                raise BuildError(f"Two skills are named `{skill}`. Rename one before packaging {entry['id']}.")
            taken.add(skill)
            source = root / "skills" / skill / "SKILL.md"
            head, name = frontmatter(source.read_text(encoding="utf-8"), source)
            if name != skill:
                raise BuildError(f"{source}: name `{name}` does not match its folder")
            out = staging / "skills" / skill / "SKILL.md"
            out.parent.mkdir(parents=True)
            out.write_text(wrapper(head, skill, entry, [s for s in skills if s != skill], agents), encoding="utf-8")
        for agent in agents:
            text = (root / "agents" / f"{agent}.md").read_text(encoding="utf-8")
            frontmatter(text, f"{entry['id']}/agents/{agent}.md")
            renamed = re.sub(r"^name:\s*\S+\s*$", f"name: {entry['id']}-{agent}", text, count=1, flags=re.M)
            (staging / "agents").mkdir(exist_ok=True)
            (staging / "agents" / f"{entry['id']}-{agent}.md").write_text(renamed, encoding="utf-8")
        lock["kits"][entry["id"]] = {
            "version": entry["kit"].get("version"), "source": entry["kit"]["source"],
            "files": {p.relative_to(staging).as_posix(): digest(p.read_bytes())
                      for p in sorted(root.rglob("*")) if p.is_file()}}
    (staging / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    (staging / "kit-lock.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return catalog, lock


def build(out, adds=(), archive=None, skip_release=False, cache=REPO / "dist" / ".cache"):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        staging = Path(temporary) / "kit"
        catalog, lock = stage(staging, adds, archive, skip_release, cache)
        files = sorted(p for p in staging.rglob("*") if p.is_file())
        with ZipFile(out, "w", ZIP_DEFLATED) as archive_out:
            for path in files:
                info = ZipInfo(path.relative_to(staging).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive_out.writestr(info, path.read_bytes())
    return {"zip": str(out), "files": len(files), "sha256": digest(out.read_bytes()),
            "kits": {k: v["version"] for k, v in lock["kits"].items()},
            "routines": [r["id"] for r in catalog["routines"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--add", action="append", default=[], metavar="REPO",
                        help="A repository with a ROUTINE.json at its root. Repeatable.")
    parser.add_argument("--archive", help="A downloaded copy of the release ZIP, instead of fetching it.")
    parser.add_argument("--skip-release", action="store_true", help="Leave out kits that come from a release ZIP.")
    parser.add_argument("--out", default=str(REPO / "dist" / "OnePromptMan-routines.zip"))
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.out, args.add, args.archive, args.skip_release), indent=2))
    except (BuildError, OSError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"Build stopped: {error}")


if __name__ == "__main__":
    main()
