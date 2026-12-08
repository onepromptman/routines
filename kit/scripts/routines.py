#!/usr/bin/env python3
"""OnePromptMan routines: the menu, setup helpers and the ATS follow-up engine.

Standard library only, Python 3.10+. The decisions below are rules, not model
judgment: the same export and profile always give the same list. Nothing here
contacts anyone or writes to an ATS.

  routines.py menu
  routines.py doctor
  routines.py watch   --root W --folder screen-notes [--done FILE --result PATH]
  routines.py init    --root W --routines follow-up-queue,offer-watch [--demo]
  routines.py inspect --file export.csv
  routines.py check   --root W
  routines.py run ID  --root W [--now 2026-12-07T09:00]
  routines.py mark    --root W --routine ID --key KEY (--done | --snooze DAYS)
"""

import argparse
import csv
import html
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PROFILE = "routines-profile.json"

# field -> (required, header aliases used by `inspect` to suggest a mapping)
FIELDS = {
    "applications": {
        "application_id": (True, ["application id", "app id", "id", "candidate id"]),
        "candidate": (True, ["candidate", "candidate name", "name", "full name"]),
        "job": (True, ["job", "job title", "job name", "requisition", "role", "opening"]),
        "stage": (True, ["stage", "current stage", "interview stage", "stage name"]),
        "stage_entered_at": (True, ["stage entered", "entered stage", "stage entered at",
                                    "date entered stage", "current stage entered", "stage start"]),
        "last_activity_at": (False, ["last activity", "last activity at", "last activity date",
                                     "last contacted", "last updated"]),
        "status": (False, ["status", "application status"]),
        "recruiter": (False, ["recruiter", "recruiter name"]),
        "hiring_manager": (False, ["hiring manager", "hm"]),
        "waiting_on": (False, ["waiting on", "ball in court"]),
    },
    "interviews": {
        "interview_id": (True, ["interview id", "id", "scorecard id"]),
        "candidate": (True, ["candidate", "candidate name", "name"]),
        "job": (True, ["job", "job title", "job name", "requisition", "role"]),
        "interviewer": (True, ["interviewer", "interviewer name", "scorecard owner"]),
        "interview_at": (True, ["interview at", "interview date", "interview time",
                                "scheduled at", "interview start", "start time"]),
        "scorecard_submitted_at": (True, ["scorecard submitted", "scorecard submitted at",
                                          "feedback submitted", "submitted at", "feedback submitted at"]),
        "debrief_at": (False, ["debrief", "debrief at", "debrief date", "debrief time"]),
        "status": (False, ["status", "interview status"]),
    },
    "offers": {
        "offer_id": (True, ["offer id", "id"]),
        "candidate": (True, ["candidate", "candidate name", "name"]),
        "job": (True, ["job", "job title", "job name", "requisition", "role"]),
        "status": (True, ["status", "offer status"]),
        "created_at": (False, ["created", "created at", "offer created", "created date"]),
        "sent_at": (False, ["sent", "sent at", "sent date", "offer sent", "extended at"]),
        "expires_at": (False, ["expires", "expires at", "expiration", "expiration date", "offer expires"]),
        "approver": (False, ["approver", "pending approver", "current approver"]),
        "start_date": (False, ["start date", "start", "proposed start date"]),
        "last_touch_at": (False, ["last touch", "last contacted", "last activity", "last activity at"]),
        "recruiter": (False, ["recruiter", "recruiter name"]),
    },
}
ROUTINE_INPUT = {"follow-up-queue": "applications", "scorecard-chaser": "interviews",
                 "offer-watch": "offers", "req-health": "applications"}
DEFAULTS = {
    "follow_up_queue": {"default_sla_days": 5, "candidate_nudge_days": 3,
                        "candidate_close_days": 10, "escalate_multiple": 2},
    "scorecard_chaser": {"sla_hours": 24, "debrief_risk_hours": 24},
    "offer_watch": {"approval_days": 2, "response_days": 3, "expiry_warning_days": 2,
                    "keep_warm_days": 10},
    "req_health": {"min_active": 5, "late_stage_min_order": 5, "stall_days": 7, "blocked_share": 0.4},
}
CLOSED = re.compile(r"reject|hired|archiv|withdr|declin|closed|cancel", re.I)
TIERS = ("Now", "Today", "Watch")
DATE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M",
                "%m/%d/%Y %I:%M %p", "%m/%d/%Y", "%m/%d/%y", "%d-%b-%Y", "%b %d, %Y", "%B %d, %Y")


class Stop(Exception):
    """A blocker the person has to fix. Reported and exits 1."""


# ---------------------------------------------------------------- helpers

def parse_dt(value):
    """Return a naive datetime, or None when the cell is blank or unreadable."""
    text = (value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
        return parsed
    except ValueError:
        pass
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


def norm(header):
    return re.sub(r"[^a-z0-9]+", " ", header.lower()).strip()


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def load_json(path, default=None):
    path = Path(path)
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_profile(root):
    profile = load_json(Path(root) / PROFILE)
    if profile is None:
        raise Stop(f"No {PROFILE} in {root}. Run setup from the routines menu first.")
    return profile


def settings(profile, key):
    return {**DEFAULTS[key], **profile.get(key, {})}


def load_rows(root, profile, kind):
    """Rows renamed to the engine's field names, using the profile's column map."""
    spec = profile.get("inputs", {}).get(kind) or {}
    if not spec.get("path"):
        raise Stop(f"The profile has no {kind} export path. Finish setup for this routine.")
    path = Path(spec["path"])
    path = path if path.is_absolute() else Path(root) / path
    if not path.is_file():
        raise Stop(f"Export not found: {path}. Save a fresh {kind} export there and rerun.")
    headers, raw = read_csv(path)
    columns = spec.get("columns", {})
    missing = [f for f, (required, _) in FIELDS[kind].items()
               if required and columns.get(f) not in headers]
    if missing:
        raise Stop(f"{path.name} is missing mapped columns for: {', '.join(missing)}. "
                   f"Run `inspect --file` and update the column map.")
    rows = [{f: (r.get(h) or "").strip() for f, h in columns.items() if h in headers} for r in raw]
    stamp = datetime.fromtimestamp(path.stat().st_mtime)
    return rows, {"file": str(path), "rows": len(rows), "modified": stamp.isoformat(timespec="minutes")}


def who(profile, row, id_field):
    if profile.get("mask_names"):
        return f"Candidate {row.get(id_field) or '?'}"
    return row.get("candidate") or f"Candidate {row.get(id_field) or '?'}"


def item(key, tier, decision, reason, person, job, owner, score, facts):
    return {"key": key, "tier": tier, "decision": decision, "reason": reason, "candidate": person,
            "job": job, "owner": owner, "score": round(score, 2), "facts": facts}


def days(n):
    return f"{n} day" + ("" if n == 1 else "s")


# ---------------------------------------------------------------- routines

def follow_up_queue(rows, profile, now):
    cfg, stages = settings(profile, "follow_up_queue"), profile.get("stages", {})
    items, unknown, unmapped, on_track, skipped = [], [], set(), 0, 0
    for row in rows:
        if CLOSED.search(row.get("status", "")):
            skipped += 1
            continue
        person, stage = who(profile, row, "application_id"), row.get("stage", "")
        entered = parse_dt(row.get("stage_entered_at"))
        if entered is None:
            unknown.append({"candidate": person, "job": row.get("job", ""), "stage": stage,
                            "why": "No readable date for when they entered this stage."})
            continue
        stage_cfg = stages.get(stage)
        if stage_cfg is None:
            unmapped.add(stage)
            stage_cfg = {}
        owner = (row.get("waiting_on") or stage_cfg.get("owner") or "recruiter").lower().replace(" ", "_")
        sla = int(stage_cfg.get("sla_days", cfg["default_sla_days"]))
        order = float(stage_cfg.get("order", 1))
        in_stage = (now.date() - entered.date()).days
        last = parse_dt(row.get("last_activity_at"))
        idle = (now.date() - last.date()).days if last else in_stage
        facts = {"stage": stage, "days_in_stage": in_stage, "days_idle": idle, "sla_days": sla,
                 "recruiter": row.get("recruiter", ""), "hiring_manager": row.get("hiring_manager", "")}
        key = f"{row.get('application_id')}|{stage}"
        if owner == "candidate":
            if idle >= cfg["candidate_close_days"]:
                tier, decision = "Now", "Send a final nudge with a date, or close out"
                reason = f"No candidate activity for {days(idle)} in {stage}."
            elif idle >= cfg["candidate_nudge_days"]:
                tier, decision = "Today", "Nudge the candidate"
                reason = f"Waiting on the candidate for {days(idle)} in {stage}."
            else:
                on_track += 1
                continue
            score = idle / max(cfg["candidate_nudge_days"], 1) + order / 10
        else:
            named = row.get("hiring_manager") if owner != "recruiter" else ""
            target = named or owner.replace("_", " ")
            if in_stage > sla * cfg["escalate_multiple"]:
                tier = "Now"
                decision = ("Overdue with you: advance or decline" if owner == "recruiter"
                            else f"Escalate: {target} is well past the agreed time")
            elif in_stage > sla:
                tier = "Today"
                decision = "Your move: advance or decline" if owner == "recruiter" else f"Chase {target}"
            elif in_stage == sla:
                tier = "Watch"
                decision = "Due today" if owner == "recruiter" else f"Due from {target} today"
            else:
                on_track += 1
                continue
            reason = f"{days(in_stage)} in {stage}; the agreed time is {days(sla)}."
            score = in_stage / max(sla, 1) + order / 10
        items.append(item(key, tier, decision, reason, person, row.get("job", ""), owner, score, facts))
    return {"items": items, "unknown": unknown,
            "counts": {"active": len(rows) - skipped, "closed_skipped": skipped, "on_track": on_track},
            "warnings": ([f"Stages with no owner or agreed time, treated as yours at "
                          f"{days(cfg['default_sla_days'])}: {', '.join(sorted(unmapped))}"]
                         if unmapped else [])}


def scorecard_chaser(rows, profile, now):
    cfg = settings(profile, "scorecard_chaser")
    items, unknown, upcoming, submitted = [], [], 0, 0
    debriefs = {}
    for row in rows:
        if CLOSED.search(row.get("status", "")):
            continue
        person = who(profile, row, "interview_id")
        group = debriefs.setdefault((person, row.get("job", "")),
                                    {"expected": 0, "submitted": 0, "unknown": 0, "debrief_at": None})
        when = parse_dt(row.get("interview_at"))
        debrief = parse_dt(row.get("debrief_at"))
        if debrief and (group["debrief_at"] is None or debrief < group["debrief_at"]):
            group["debrief_at"] = debrief
        if when is None:
            group["unknown"] += 1
            unknown.append({"candidate": person, "job": row.get("job", ""),
                            "stage": row.get("interviewer", ""),
                            "why": "No readable interview time, so feedback cannot be called due or done."})
            continue
        if when > now:
            upcoming += 1
            continue
        group["expected"] += 1
        if row.get("scorecard_submitted_at"):
            group["submitted"] += 1
            submitted += 1
            continue
        hours = (now - when).total_seconds() / 3600
        to_debrief = (debrief - now).total_seconds() / 3600 if debrief else None
        facts = {"interviewer": row.get("interviewer", ""), "hours_since_interview": round(hours),
                 "sla_hours": cfg["sla_hours"],
                 "hours_to_debrief": None if to_debrief is None else round(to_debrief)}
        if to_debrief is not None and to_debrief <= cfg["debrief_risk_hours"]:
            tier, decision = "Now", f"Chase {row.get('interviewer')} now, or move the debrief"
            reason = ("The debrief has passed without this feedback." if to_debrief < 0
                      else f"Debrief in {round(to_debrief)} hours and this feedback is missing.")
            score = 100 - max(to_debrief, 0) / 24
        elif hours > cfg["sla_hours"]:
            tier, decision = "Today", f"Chase {row.get('interviewer')}"
            reason = f"Feedback is {round(hours)} hours old; the agreed time is {cfg['sla_hours']} hours."
            score = hours / cfg["sla_hours"]
        else:
            tier, decision = "Watch", "Not due yet"
            reason = f"Interviewed {round(hours)} hours ago; due at {cfg['sla_hours']} hours."
            score = hours / cfg["sla_hours"] / 10
        items.append(item(f"{row.get('interview_id')}", tier, decision, reason, person,
                          row.get("job", ""), row.get("interviewer", ""), score, facts))
    rollup = []
    for (person, job), g in sorted(debriefs.items()):
        if g["expected"] or g["unknown"]:
            ready = g["expected"] > 0 and g["submitted"] == g["expected"] and not g["unknown"]
            rollup.append({"candidate": person, "job": job, "submitted": g["submitted"],
                           "expected": g["expected"], "unknown": g["unknown"], "ready": ready,
                           "debrief_at": g["debrief_at"].isoformat(timespec="minutes")
                           if g["debrief_at"] else None})
    return {"items": items, "unknown": unknown, "debriefs": rollup,
            "counts": {"submitted": submitted, "upcoming_interviews": upcoming,
                       "debriefs_ready": sum(1 for r in rollup if r["ready"]),
                       "debriefs_not_ready": sum(1 for r in rollup if not r["ready"])},
            "warnings": []}


def offer_watch(rows, profile, now):
    cfg = settings(profile, "offer_watch")
    items, unknown, quiet, skipped = [], [], 0, 0
    today = now.date()
    for row in rows:
        status = row.get("status", "").lower()
        person, job = who(profile, row, "offer_id"), row.get("job", "")
        key = f"{row.get('offer_id')}|{status}"
        facts = {"status": row.get("status", ""), "approver": row.get("approver", ""),
                 "recruiter": row.get("recruiter", "")}

        def since(field):
            value = parse_dt(row.get(field))
            return None if value is None else (today - value.date()).days

        def missing(field, label):
            unknown.append({"candidate": person, "job": job, "stage": row.get("status", ""),
                            "why": f"No readable {label}, so this offer cannot be timed."})

        if "accept" in status or "signed" in status:
            start = parse_dt(row.get("start_date"))
            if start is None:
                missing("start_date", "start date")
                continue
            to_start = (start.date() - today).days
            if to_start < 0:
                skipped += 1
                continue
            silent = next((s for s in (since("last_touch_at"), since("sent_at")) if s is not None), None)
            if silent is None:
                missing("last_touch_at", "last contact date")
                continue
            facts.update(days_to_start=to_start, days_silent=silent)
            if silent >= cfg["keep_warm_days"]:
                tier = "Now" if to_start <= 7 else "Today"
                items.append(item(key, tier, "Send a keep-warm note before the start date",
                                  f"Accepted, starts in {days(to_start)}, no contact for {days(silent)}.",
                                  person, job, "recruiter", silent / cfg["keep_warm_days"] + (1 if tier == "Now" else 0),
                                  facts))
            else:
                quiet += 1
        elif re.search(r"declin|reject|withdr|rescind|cancel|expired", status):
            skipped += 1
        elif "approv" in status or "draft" in status:
            waited = since("created_at")
            if waited is None:
                missing("created_at", "created date")
                continue
            facts.update(days_in_approval=waited)
            approver = row.get("approver") or "the approver"
            if waited > cfg["approval_days"]:
                tier = "Now" if waited > cfg["approval_days"] * 2 else "Today"
                items.append(item(key, tier, f"Chase {approver} for approval",
                                  f"In approval for {days(waited)}; the agreed time is {days(cfg['approval_days'])}.",
                                  person, job, approver, waited / max(cfg["approval_days"], 1) + 1, facts))
            else:
                quiet += 1
        elif re.search(r"sent|extend|pending|outstanding|open", status):
            waited, expires = since("sent_at"), parse_dt(row.get("expires_at"))
            to_expiry = (expires.date() - today).days if expires else None
            facts.update(days_since_sent=waited, days_to_expiry=to_expiry)
            if to_expiry is not None and to_expiry < 0:
                items.append(item(key, "Now", "Expired without an answer: extend or withdraw",
                                  f"The offer expired {days(-to_expiry)} ago.", person, job, "recruiter", 50, facts))
            elif to_expiry is not None and to_expiry <= cfg["expiry_warning_days"]:
                items.append(item(key, "Now", "Call the candidate today",
                                  f"The offer expires in {days(to_expiry)} and has no answer.",
                                  person, job, "recruiter", 40 - to_expiry, facts))
            elif waited is None:
                missing("sent_at", "sent date")
            elif waited >= cfg["response_days"]:
                items.append(item(key, "Today", "Check in with the candidate",
                                  f"Sent {days(waited)} ago with no answer.", person, job, "recruiter",
                                  waited / max(cfg["response_days"], 1), facts))
            else:
                quiet += 1
        else:
            unknown.append({"candidate": person, "job": job, "stage": row.get("status", ""),
                            "why": "Offer status not recognized. Add it to the status notes in setup."})
    return {"items": items, "unknown": unknown,
            "counts": {"offers": len(rows), "on_track": quiet, "closed_skipped": skipped}, "warnings": []}


def req_health(rows, profile, now):
    """One line per role, from the same applications export the Follow-Up Queue reads."""
    cfg, fq, stages = settings(profile, "req_health"), settings(profile, "follow_up_queue"), profile.get("stages", {})
    jobs = {}
    for row in rows:
        job = jobs.setdefault(row.get("job") or "(no job name)", {
            "active": 0, "closed": 0, "undated": 0, "late": 0, "escalated": 0, "last_move": None, "hm": "",
            "over": {"recruiter": 0, "hiring_manager": 0, "candidate": 0}})
        if CLOSED.search(row.get("status", "")):
            job["closed"] += 1
            continue
        job["active"] += 1
        job["hm"] = job["hm"] or row.get("hiring_manager", "")
        entered = parse_dt(row.get("stage_entered_at"))
        if entered is None:
            job["undated"] += 1
            continue
        stage_cfg = stages.get(row.get("stage", ""), {})
        owner = (row.get("waiting_on") or stage_cfg.get("owner") or "recruiter").lower().replace(" ", "_")
        owner = owner if owner in job["over"] else "hiring_manager"
        sla = int(stage_cfg.get("sla_days", fq["default_sla_days"]))
        in_stage = (now.date() - entered.date()).days
        last = parse_dt(row.get("last_activity_at"))
        idle = (now.date() - last.date()).days if last else in_stage
        job["last_move"] = in_stage if job["last_move"] is None else min(job["last_move"], in_stage)
        job["late"] += float(stage_cfg.get("order", 1)) >= cfg["late_stage_min_order"]
        if (idle >= fq["candidate_nudge_days"]) if owner == "candidate" else (in_stage > sla):
            job["over"][owner] += 1
        job["escalated"] += owner != "candidate" and in_stage > sla * fq["escalate_multiple"]
    items, unknown, healthy = [], [], 0
    for name, j in sorted(jobs.items()):
        dated = j["active"] - j["undated"]
        label = f"{j['active']} active" + (f" · {j['hm']}" if j["hm"] else "")
        hm = j["hm"] or "the hiring manager"

        def blocked(owner):
            return j["over"][owner] >= 2 and j["over"][owner] / dated >= cfg["blocked_share"]

        if j["active"] == 0:
            tier, kind, decision = "Watch", "empty", "No active candidates: confirm the role is still open"
            reason = f"Every application for this role in the export is closed ({j['closed']})."
        elif dated == 0:
            unknown.append({"candidate": name, "job": label, "stage": "",
                            "why": "No readable stage dates for any active candidate on this role."})
            continue
        elif blocked("hiring_manager"):
            tier, kind, decision = ("Now" if j["escalated"] else "Today"), "hm", f"Unblock {hm}"
            reason = f"{j['over']['hiring_manager']} of {dated} candidates are past the agreed time with the hiring manager."
        elif blocked("recruiter"):
            tier, kind, decision = "Today", "recruiter", "Clear your backlog on this role"
            reason = f"{j['over']['recruiter']} of {dated} candidates are past the agreed time with you."
        elif blocked("candidate"):
            tier, kind, decision = "Today", "candidate", "Candidates are going quiet: nudge them, or shorten the step"
            reason = f"{j['over']['candidate']} of {dated} candidates have not responded in {days(fq['candidate_nudge_days'])} or more."
        elif j["last_move"] >= cfg["stall_days"]:
            tier, kind, decision = "Now", "stalled", f"Stalled: move one candidate, or reset the role with {hm}"
            reason = f"No candidate has changed stage in {days(j['last_move'])}."
        elif not j["late"] and j["active"] < cfg["min_active"]:
            tier, kind, decision = "Today", "thin", "Thin pipeline: source more"
            reason = f"{j['active']} active and none in a late stage; the floor is {cfg['min_active']}."
        elif j["late"]:
            tier, kind, decision = "Watch", "closing", "Close it out: push the late-stage candidates to a decision"
            reason = f"{int(j['late'])} in a late stage and nothing is blocked."
        else:
            healthy += 1
            continue
        facts = {"active": j["active"], "closed": j["closed"], "late_stage": int(j["late"]), "undated": j["undated"],
                 "past_agreed_time": j["over"], "days_since_last_stage_change": j["last_move"]}
        score = sum(j["over"].values()) / max(dated, 1) + j["escalated"] + (j["last_move"] or 0) / 100
        items.append(item(f"{name}|{kind}", tier, decision, reason, name, label, kind, score, facts))
    return {"items": items, "unknown": unknown,
            "counts": {"roles": len(jobs), "healthy": healthy,
                       "active_candidates": sum(j["active"] for j in jobs.values())},
            "warnings": ["An applications export cannot show whether a role is open, or roles with no applicants at all."]}


ROUTINES = {"follow-up-queue": ("Follow-Up Queue", follow_up_queue),
            "scorecard-chaser": ("Scorecard Chaser", scorecard_chaser),
            "offer-watch": ("Offer Watch", offer_watch),
            "req-health": ("Req Health", req_health)}


# ---------------------------------------------------------------- ledger and output

def apply_ledger(root, routine, result, now):
    """Remember what was already shown, hide snoozed and done items, prune resolved ones."""
    path = Path(root) / "state" / f"{routine}.json"
    ledger = load_json(path, {"items": {}})["items"]
    today, kept, live = now.date().isoformat(), [], {}
    hidden = {"snoozed": 0, "marked_done": 0}
    for entry in result["items"]:
        record = ledger.get(entry["key"], {"first_seen": today, "runs": 0})
        if record.get("last_seen") != today:
            record["runs"] = record.get("runs", 0) + 1
        record["last_seen"] = today
        live[entry["key"]] = record
        if record.get("done"):
            hidden["marked_done"] += 1
        elif record.get("snoozed_until", "") > today:
            hidden["snoozed"] += 1
        else:
            entry["first_seen"], entry["runs_on_list"] = record["first_seen"], record["runs"]
            kept.append(entry)
    result["cleared_since_last_run"] = len(set(ledger) - set(live))
    result["hidden"] = hidden
    result["items"] = sorted(kept, key=lambda e: (TIERS.index(e["tier"]), -e["score"], e["candidate"]))
    save_json(path, {"items": live})


def to_markdown(title, result):
    lines = [f"# {title} · {result['date']}", "",
             f"Export: `{Path(result['source']['file']).name}`, {result['source']['rows']} rows, "
             f"saved {result['source']['modified']}.", ""]
    if result.get("stale_export"):
        lines += [f"**Old export.** {result['stale_export']}", ""]
    for tier in TIERS:
        chosen = [e for e in result["items"] if e["tier"] == tier]
        lines += [f"## {tier} ({len(chosen)})", ""]
        for e in chosen:
            seen = f" · on this list since {e['first_seen']}" if e.get("runs_on_list", 1) > 1 else ""
            lines += [f"- **{e['candidate']}** · {e['job']}", f"  - Do: {e['decision']}",
                      f"  - Why: {e['reason']}{seen}", f"  - Key: `{e['key']}`"]
        lines.append("" if chosen else "Nothing here.\n")
    if result.get("debriefs"):
        lines += ["## Debriefs", ""]
        for d in result["debriefs"]:
            state = "ready" if d["ready"] else "not ready"
            extra = f", {d['unknown']} unknown" if d["unknown"] else ""
            lines.append(f"- {d['candidate']} · {d['job']}: {d['submitted']}/{d['expected']} "
                         f"submitted{extra}, {state}" + (f", debrief {d['debrief_at']}" if d["debrief_at"] else ""))
        lines.append("")
    if result["unknown"]:
        lines += [f"## Could not judge ({len(result['unknown'])})", ""]
        lines += [f"- {u['candidate']} · {u['job']} · {u['stage']}: {u['why']}" for u in result["unknown"]]
        lines.append("")
    lines += ["## Counts", ""] + [f"- {k.replace('_', ' ')}: {v}" for k, v in result["counts"].items()]
    lines += [f"- cleared since last run: {result['cleared_since_last_run']}",
              f"- hidden (snoozed): {result['hidden']['snoozed']}",
              f"- hidden (marked done): {result['hidden']['marked_done']}", ""]
    lines += [f"> {w}" for w in result["warnings"]]
    lines += ["", "Nothing was sent or changed. A person acts on every item."]
    return "\n".join(lines) + "\n"


def to_html(title, result):
    esc = html.escape
    colors = {"Now": "#b42318", "Today": "#b54708", "Watch": "#475467"}
    parts = [f"<!doctype html><meta charset='utf-8'><title>{esc(title)}</title><style>"
             "body{font:15px/1.5 system-ui,sans-serif;max-width:760px;margin:32px auto;padding:0 16px;color:#101828}"
             "h1{font-size:22px;margin:0}h2{font-size:15px;margin:24px 0 8px}.m{color:#667085;font-size:13px}"
             ".c{border:1px solid #eaecf0;border-radius:10px;padding:12px 14px;margin:8px 0}"
             ".t{font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase}"
             ".w{background:#fffaeb;border:1px solid #fedf89;border-radius:8px;padding:8px 12px;margin:8px 0}"
             f"</style><h1>{esc(title)}</h1><div class='m'>{esc(result['date'])} · "
             f"{esc(Path(result['source']['file']).name)} · {result['source']['rows']} rows</div>"]
    if result.get("stale_export"):
        parts.append(f"<div class='w'><b>Old export.</b> {esc(result['stale_export'])}</div>")
    for tier in TIERS:
        chosen = [e for e in result["items"] if e["tier"] == tier]
        parts.append(f"<h2 style='color:{colors[tier]}'>{tier} · {len(chosen)}</h2>")
        for e in chosen:
            seen = f" · on this list since {esc(e['first_seen'])}" if e.get("runs_on_list", 1) > 1 else ""
            parts.append(f"<div class='c'><div class='t' style='color:{colors[tier]}'>{esc(e['decision'])}</div>"
                         f"<b>{esc(e['candidate'])}</b> · {esc(e['job'])}"
                         f"<div class='m'>{esc(e['reason'])}{seen}</div></div>")
        if not chosen:
            parts.append("<div class='m'>Nothing here.</div>")
    if result["unknown"]:
        parts.append(f"<h2>Could not judge · {len(result['unknown'])}</h2>")
        parts += [f"<div class='c'><b>{esc(u['candidate'])}</b> · {esc(u['job'])}"
                  f"<div class='m'>{esc(u['why'])}</div></div>" for u in result["unknown"]]
    parts += [f"<div class='w'>{esc(w)}</div>" for w in result["warnings"]]
    parts.append("<p class='m'>Nothing was sent or changed. A person acts on every item.</p>")
    return "".join(parts)


# ---------------------------------------------------------------- commands

def load_catalog():
    """The catalog, with `where` worked out from what this copy of the package holds."""
    catalog = load_json(KIT / "catalog.json")
    for routine in catalog["routines"]:
        kit = routine.get("kit")
        if routine["id"] in ROUTINES:
            routine["where"], routine["setup_skill"], routine["run_skill"] = "native", "routines", routine["id"]
        elif kit and (KIT / "kits" / routine["id"]).is_dir():
            routine["where"] = "kit"
            routine["setup_skill"], routine["run_skill"] = kit["skills"]["setup"], kit["skills"]["run"]
        else:
            routine["where"] = "not in this build"
    return catalog


def cmd_menu(args):
    catalog = load_catalog()
    if args.json:
        print(json.dumps(catalog, indent=2))
        return
    print(f"OnePromptMan routines · kit {catalog['kit_version']}\n")
    group = None
    for number, r in enumerate(catalog["routines"], 1):
        if r["group"] != group:
            group = r["group"]
            print(f"{group.upper()}")
        where = "not in this build" if r["where"] == "not in this build" else "in this package"
        print(f"  {number}. {r['name']} ({r['cadence']}, {where})\n     {r['one_line']}\n"
              f"     Helps you decide: {r['decision']}\n     Needs: {'; '.join(r['needs'])}\n"
              f"     Status: {r['status']}\n")
    print("Pick one or more by number or name. Setup asks a few questions, then runs once before any schedule.")


def sha256(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cmd_doctor(args):
    """Check that every packaged kit is whole and unchanged since the package was built."""
    lock = load_json(KIT / "kit-lock.json", {"kits": {}})
    report, ok = {"python": sys.version.split()[0], "native": sorted(ROUTINES), "kits": {}}, True
    for kit_id, kit in lock["kits"].items():
        bad = [f for f, digest in kit["files"].items()
               if not (KIT / f).is_file() or sha256(KIT / f) != digest]
        report["kits"][kit_id] = {"version": kit.get("version"), "files": len(kit["files"]),
                                  "missing_or_changed": bad}
        ok = ok and not bad
    print(json.dumps(report, indent=2))
    if not ok:
        raise SystemExit(1)


def cmd_watch(args):
    """A folder as a trigger: list files not handled yet, or record one as handled."""
    root = Path(args.root).expanduser().resolve()
    folder = root / args.folder
    folder.mkdir(parents=True, exist_ok=True)
    path = root / "state" / f"watch-{re.sub(r'[^a-z0-9]+', '-', args.folder.lower()).strip('-')}.json"
    seen = load_json(path, {"handled": {}})
    if args.done:
        target = folder / args.done
        if not target.is_file():
            raise Stop(f"No file {args.done} in {folder}.")
        seen["handled"][sha256(target)] = {"file": args.done, "at": datetime.now().isoformat(timespec="minutes"),
                                           "result": args.result or ""}
        save_json(path, seen)
    files = sorted(f for f in folder.iterdir() if f.is_file() and not f.name.startswith("."))
    new = [f.name for f in files if sha256(f) not in seen["handled"]]
    print(json.dumps({"folder": str(folder), "new": new, "handled": len(files) - len(new)}, indent=2))


def cmd_init(args):
    root = Path(args.root).expanduser().resolve()
    chosen = [r.strip() for r in args.routines.split(",") if r.strip()]
    bad = [r for r in chosen if r not in ROUTINES]
    if bad:
        raise Stop(f"`init` sets up the ATS follow-up routines only ({', '.join(ROUTINES)}). "
                   f"For {', '.join(bad)}, use that kit's own setup skill from the menu.")
    for folder in ("inbox", "runs", "state"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    path = root / PROFILE
    profile = load_json(path, {"organization": "", "mask_names": False, "routines": [],
                               "inputs": {}, "stages": {}})
    if args.demo:
        demo = load_json(KIT / "fixtures" / "demo-profile.json")
        for kind in {ROUTINE_INPUT[r] for r in chosen}:
            shutil.copyfile(KIT / "fixtures" / f"{kind}.csv", root / "inbox" / f"{kind}.csv")
            profile["inputs"][kind] = demo["inputs"][kind]
        profile.update(organization=demo["organization"], stages=demo["stages"], demo=True,
                       demo_now=demo["demo_now"])
    for routine in chosen:
        if routine not in profile["routines"]:
            profile["routines"].append(routine)
        kind = ROUTINE_INPUT[routine]
        profile["inputs"].setdefault(kind, {"path": f"inbox/{kind}.csv", "columns": {}})
        profile.setdefault(routine.replace("-", "_"), dict(DEFAULTS[routine.replace("-", "_")]))
    save_json(path, profile)
    print(json.dumps({"workspace": str(root), "profile": str(path), "routines": profile["routines"],
                      "demo": bool(args.demo)}, indent=2))


def cmd_inspect(args):
    headers, rows = read_csv(args.file)
    by_norm = {norm(h): h for h in headers}
    report = {"file": args.file, "rows": len(rows), "headers": headers, "suggested": {}}
    for kind, fields in FIELDS.items():
        mapping = {f: next((by_norm[a] for a in [f.replace("_", " ")] + aliases if a in by_norm), None)
                   for f, (_, aliases) in fields.items()}
        missing = [f for f, (required, _) in fields.items() if required and not mapping[f]]
        report["suggested"][kind] = {"columns": {f: h for f, h in mapping.items() if h},
                                     "required_not_found": missing}
    best = min(report["suggested"], key=lambda k: len(report["suggested"][k]["required_not_found"]))
    report["looks_like"] = best
    for field in ("stage", "status"):
        header = report["suggested"][best]["columns"].get(field)
        if header:
            values = {}
            for row in rows:
                values[row.get(header, "")] = values.get(row.get(header, ""), 0) + 1
            report[f"{field}_values"] = dict(sorted(values.items(), key=lambda kv: -kv[1]))
    print(json.dumps(report, indent=2))


def cmd_check(args):
    root = Path(args.root).expanduser().resolve()
    profile, report, ok = load_profile(root), {}, True
    for routine in profile.get("routines", []):
        kind = ROUTINE_INPUT[routine]
        try:
            rows, source = load_rows(root, profile, kind)
        except Stop as error:
            report[routine], ok = {"ready": False, "blocker": str(error)}, False
            continue
        dated = [f for f in FIELDS[kind] if f.endswith(("_at", "_date")) and any(f in r for r in rows)]
        unreadable = {f: sum(1 for r in rows if r.get(f) and parse_dt(r[f]) is None) for f in dated}
        unreadable = {f: n for f, n in unreadable.items() if n}
        entry = {"ready": True, "source": source, "unreadable_dates": unreadable}
        if routine == "follow-up-queue":
            entry["stages_without_settings"] = sorted({r["stage"] for r in rows} - set(profile.get("stages", {})))
        report[routine] = entry
    print(json.dumps(report, indent=2))
    if not ok or not report:
        raise SystemExit(1)


def cmd_run(args):
    root = Path(args.root).expanduser().resolve()
    title, engine = ROUTINES[args.routine]
    profile = load_profile(root)
    demo_now = profile.get("demo_now") if profile.get("demo") else None
    now = parse_dt(args.now or demo_now) if (args.now or demo_now) else datetime.now()
    if now is None:
        raise Stop("--now must look like 2026-12-07T09:00.")
    rows, source = load_rows(root, profile, ROUTINE_INPUT[args.routine])
    result = engine(rows, profile, now)
    result.update(routine=args.routine, date=now.date().isoformat(), source=source)
    age = (now - parse_dt(source["modified"])).days
    if age >= int(profile.get("stale_export_days", 2)) and not profile.get("demo"):
        result["stale_export"] = f"This export was saved {days(age)} ago. Items may already be handled."
    apply_ledger(root, args.routine, result, now)
    out = root / "runs" / result["date"]
    save_json(out / f"{args.routine}.json", result)
    (out / f"{args.routine}.md").write_text(to_markdown(title, result), encoding="utf-8")
    (out / f"{args.routine}.html").write_text(to_html(title, result), encoding="utf-8")
    print(json.dumps({"routine": args.routine, "date": result["date"],
                      "tiers": {t: sum(1 for e in result["items"] if e["tier"] == t) for t in TIERS},
                      "could_not_judge": len(result["unknown"]), "counts": result["counts"],
                      "cleared_since_last_run": result["cleared_since_last_run"],
                      "hidden": result["hidden"], "warnings": result["warnings"],
                      "stale_export": result.get("stale_export"),
                      "files": [str(out / f"{args.routine}.{ext}") for ext in ("md", "html", "json")]}, indent=2))


def cmd_mark(args):
    root = Path(args.root).expanduser().resolve()
    path = root / "state" / f"{args.routine}.json"
    ledger = load_json(path, {"items": {}})
    if args.key not in ledger["items"]:
        raise Stop(f"No item with key {args.key} in the {args.routine} history. Copy the key from the latest run.")
    record = ledger["items"][args.key]
    if args.done:
        record["done"] = True
    else:
        record["snoozed_until"] = (datetime.now().date() + timedelta(days=args.snooze)).isoformat()
    save_json(path, ledger)
    print(json.dumps({args.key: record}, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("menu"); p.add_argument("--json", action="store_true"); p.set_defaults(func=cmd_menu)
    p = sub.add_parser("doctor"); p.set_defaults(func=cmd_doctor)
    p = sub.add_parser("watch"); p.add_argument("--root", required=True)
    p.add_argument("--folder", required=True); p.add_argument("--done"); p.add_argument("--result")
    p.set_defaults(func=cmd_watch)
    p = sub.add_parser("init"); p.add_argument("--root", required=True)
    p.add_argument("--routines", required=True); p.add_argument("--demo", action="store_true")
    p.set_defaults(func=cmd_init)
    p = sub.add_parser("inspect"); p.add_argument("--file", required=True); p.set_defaults(func=cmd_inspect)
    p = sub.add_parser("check"); p.add_argument("--root", required=True); p.set_defaults(func=cmd_check)
    p = sub.add_parser("run"); p.add_argument("routine", choices=sorted(ROUTINES))
    p.add_argument("--root", required=True); p.add_argument("--now"); p.set_defaults(func=cmd_run)
    p = sub.add_parser("mark"); p.add_argument("--root", required=True)
    p.add_argument("--routine", required=True, choices=sorted(ROUTINES)); p.add_argument("--key", required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--done", action="store_true"); group.add_argument("--snooze", type=int)
    p.set_defaults(func=cmd_mark)
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except Stop as error:
        print(f"Stopped: {error}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
