"""Command line: preview | check | sync | pull.

  python -m runplan preview --week 1         show workouts as they'll appear
  python -m runplan check [--history]        run the guardrails (optionally with real runs)
  python -m runplan sync                     dry run: what would change in intervals.icu
  python -m runplan sync --apply             push it
  python -m runplan pull                     save recent activities to data/activities.csv
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os
import sys

import yaml

from . import render, rules
from .model import Session, load_plan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


CFG_CACHE: list = [None]


def load_all() -> tuple[dict, list[Session]]:
    cfg = yaml.safe_load(open(os.path.join(ROOT, "plan", "athlete.yaml")))
    CFG_CACHE[0] = cfg
    sessions: list[Session] = []
    for f in sorted(glob.glob(os.path.join(ROOT, "plan", "block*.yaml"))):
        sessions += load_plan(yaml.safe_load(open(f)), cfg)
    return cfg, sorted(sessions, key=lambda s: s.date)


def est_seconds(s: Session, cfg: dict) -> int:
    from .model import pace_to_sec
    easy = sum(pace_to_sec(x) for x in cfg["zones"]["E"]) / 2
    t = 0.0
    for st in s.steps:
        if st.seconds is not None and st.km is None:
            t += st.seconds
        elif st.pace:
            t += st.km * sum(pace_to_sec(x) for x in st.pace) / 2
        else:
            t += st.km * easy
    return int(round(t))


def est_load(s: Session, cfg: dict) -> int:
    """Planned training load, pace-based: hours x 100 x IF^2, IF = threshold pace / step pace.
    intervals.icu pairs a run with its workout by load when it has one, and its own estimate
    under-counts easy warm-ups/cool-downs (25 planned vs 49 actual on W1 Tue), so we set it."""
    from .model import pace_to_sec
    thr = sum(pace_to_sec(x) for x in cfg["zones"]["T"]) / 2
    easy = sum(pace_to_sec(x) for x in cfg["zones"]["E"]) / 2
    load = 0.0
    for st in s.steps:
        if st.pace:
            pace = sum(pace_to_sec(x) for x in st.pace) / 2
        elif st.label in ("hill",):
            pace = thr / 1.05
        elif st.label == "race":
            pace = thr / (1.05 if st.km and st.km <= 6 else 0.97)
        elif st.label == "walk" or st.note == "walk":
            pace = 660
        elif st.label == "jog":
            pace = 375
        elif st.label == "strides":
            pace = 330
        else:
            pace = easy
        secs = st.seconds if (st.seconds is not None and st.km is None) else st.km * pace
        load += secs / 3600 * 100 * (thr / pace) ** 2
    return int(round(load))


def to_events(s: Session, cfg: dict | None = None) -> list[dict]:
    cfg = cfg or CFG_CACHE[0]
    evs = []
    if s.is_run:
        from .purpose import purpose
        desc = render.workout_text(s)
        why = purpose(s)
        desc += f"\n{why}\n" if why else ""
        note = s.week_notes.get("note")
        evs.append({"category": "WORKOUT", "type": "Run", "external_id": s.external_id,
                    "start_date_local": f"{s.date}T00:00:00", "name": render.event_name(s),
                    "description": desc + (f"\n{note}\n" if note else ""),
                    # Estimated duration: lets intervals.icu auto-pair the completed run with this workout
                    # (pairing needs planned time/load; untargeted easy steps otherwise give it none).
                    "moving_time": est_seconds(s, cfg),
                    "icu_training_load": est_load(s, cfg),
                    "distance": round(s.km * 1000)})
    if s.strength:
        evs.append({"category": "NOTE", "external_id": f"{s.external_id}-str",
                    "start_date_local": f"{s.date}T00:00:00", "name": f"Strength {s.strength}",
                    "description": render.strength_text(s.strength, s.week_notes)})
    return evs


NOTES_SEP = "YOUR NOTES:"
OLD_SEPS = ["YOUR NOTES (kept by sync, write below this line):"]


def with_user_notes(generated: str, old_desc: str) -> str:
    """Rebuild a description from the plan but keep whatever the athlete wrote under the notes line.
    For descriptions written before the notes line existed, anything after the old generated
    text is treated as his notes."""
    generated = generated.rstrip("\n")
    for legacy in OLD_SEPS:
        old_desc = old_desc.replace(legacy, NOTES_SEP)
    if NOTES_SEP in old_desc:
        notes = old_desc.split(NOTES_SEP, 1)[1].strip("\n")
    elif old_desc.rstrip("\n").startswith(generated) and old_desc.rstrip("\n") != generated:
        notes = old_desc.rstrip("\n")[len(generated):].strip("\n")
    else:
        notes = ""
    return f"{generated}\n\n{NOTES_SEP}\n{notes}\n" if notes else f"{generated}\n\n{NOTES_SEP}\n"


def week_notes(sessions: list[Session]) -> list[dict]:
    """One calendar note per week (on the Monday): planned km, long run and the week's sessions."""
    from collections import defaultdict
    from .render import DAY_NAMES
    by = defaultdict(list)
    for s in sessions:
        by[(s.external_id.split("-w")[0], s.week)].append(s)
    out = []
    for (blk, w), ss in sorted(by.items(), key=lambda x: min(s.date for s in x[1])):
        runs = sorted([s for s in ss if s.is_run], key=lambda s: s.date)
        if not runs:
            continue
        monday = min(s.date for s in ss) - dt.timedelta(days=min(s.date for s in ss).weekday())
        total = sum(s.km for s in runs)
        longest = max(s.km for s in runs)
        lines = [f"{s.date:%a}: {s.name} - {s.km:g} km" for s in runs]
        note = ss[0].week_notes.get("note")
        if ss[0].week_notes.get("nordics"):
            lines.append(f"Nordics: {ss[0].week_notes['nordics']}")
        if note:
            lines.append(note)
        out.append({"category": "NOTE", "external_id": f"{blk}-w{w:02d}-summary",
                    "start_date_local": f"{monday}T00:00:00",
                    "name": f"W{w} plan: {total:.0f} km · {len(runs)} runs · long {longest:g} km",
                    "description": "\n".join(lines)})
    return out


def cmd_preview(a, cfg, sessions):
    for s in sessions:
        if a.week and s.week != a.week:
            continue
        print(f"=== {s.date:%a %d %b} | {render.event_name(s) if s.is_run else 'Rest/strength'}")
        if s.is_run:
            from .purpose import purpose
            print(render.workout_text(s))
            print(purpose(s) + "\n")
        if s.strength:
            print(f"[+ {render.strength_text(s.strength, s.week_notes)}]\n")


def get_history(cfg):
    from .icu import ICU
    today = dt.date.today()
    return ICU().run_history(today - dt.timedelta(days=45), today)


def cmd_check(a, cfg, sessions):
    hist = get_history(cfg) if a.history else []
    today = dt.date.today() if a.history else None
    finds = rules.check(sessions, hist, cfg, today=today)
    print("Week  Start       km     longest")
    for w, d, km, lng in rules.week_table(sessions):
        print(f"W{w:<4} {d:%d %b %Y}  {km:5.1f}  {lng:5.1f}")
    print()
    for f in finds:
        print(f)
    print(f"\n{len(finds)} rule flag(s)")
    return 0


def cmd_sync(a, cfg, sessions):
    from .icu import ICU
    icu = ICU()
    today = dt.date.today()
    start = dt.date.fromisoformat(a.start) if a.start else today
    future = [s for s in sessions if s.date >= start]
    if a.weeks:
        future = [s for s in future if s.date < start + dt.timedelta(weeks=a.weeks)]
    if not future:
        print("Nothing to sync.")
        return 0
    existing = {e.get("external_id"): e for e in icu.events(start - dt.timedelta(days=7),
                                                            max(s.date for s in future) + dt.timedelta(days=14))
                if e.get("external_id")}
    # Respect moves made in intervals.icu: keep the user's date for that session.
    for s in future:
        e = existing.get(s.external_id)
        if e and not a.reset_dates:
            d = dt.date.fromisoformat(e["start_date_local"][:10])
            if d != s.date:
                print(f"keeping your move: {s.external_id} {s.date} -> {d}")
                s.date = d
    finds = rules.check(sorted(sessions, key=lambda s: s.date), icu.run_history(today - dt.timedelta(days=45), today),
                        cfg, today=today)
    for f in finds:
        print(f)
    # Registry of workouts already sent once. Deleting a workout in intervals.icu = skipping it:
    # the sync won't recreate it (use --recreate to override).
    reg_path = os.path.join(ROOT, "data", "synced.json")
    synced = set(json.load(open(reg_path))) if os.path.exists(reg_path) else set()
    synced |= {k for k in existing if not k.startswith("warn-")}
    creates, updates, skipped = [], [], []
    wk_evs = [ev for ev in week_notes(sessions) if ev["start_date_local"][:10] >= str(start - dt.timedelta(days=6))]
    items = [(None, ev) for ev in wk_evs] + [(s, ev) for s in future for ev in to_events(s)]
    for s, ev in items:
        if True:
            old = existing.get(ev["external_id"])
            if old is None and ev["external_id"] in synced and not a.recreate:
                skipped.append(ev)
            elif old is None:
                if "description" in ev:
                    ev["description"] = with_user_notes(ev["description"], "")
                creates.append(ev)
            else:
                if "description" in ev:
                    ev["description"] = with_user_notes(ev["description"], old.get("description") or "")
                if any(old.get(k) != ev.get(k) for k in ("name", "description", "start_date_local", "moving_time",
                                                           "icu_training_load", "distance")):
                    updates.append((old["id"], ev))
    for ev in skipped:
        print(f"  skipped by you (deleted in intervals.icu): {ev['start_date_local'][:10]} {ev['name']}")
    print(f"{len(creates)} to create, {len(updates)} to update ({'APPLY' if a.apply else 'dry run'})")
    for ev in creates:
        print(f"  + {ev['start_date_local'][:10]} {ev['name']}")
    for _, ev in updates:
        print(f"  ~ {ev['start_date_local'][:10]} {ev['name']}")
    if a.apply:
        if creates:
            icu.create_events(creates)
        for eid, ev in updates:
            icu.update_event(eid, ev)
        sync_warning_notes(icu, finds, existing, today)
        synced |= {ev["external_id"] for ev in creates}
        os.makedirs(os.path.dirname(reg_path), exist_ok=True)
        json.dump(sorted(synced), open(reg_path, "w"), indent=0)
        print("Done.")
    return 0


def sync_warning_notes(icu, finds, existing, today):
    """Show rule warnings as notes in the intervals.icu calendar; remove ones that no longer apply."""
    want = {}
    for f in finds:
        if f.date < today:
            continue
        key = f"warn-{f.date}-{f.rule.split()[0]}"
        want[key] = {"category": "NOTE", "external_id": key, "start_date_local": f"{f.date}T00:00:00",
                     "name": f"Rule flag: {f.rule[3:]} (your call)", "description": f.msg}
    stale = [k for k in existing if k.startswith("warn-") and k not in want]
    new = [ev for k, ev in want.items() if k not in existing]
    if stale:
        icu.delete_events(stale)
    if new:
        icu.create_events(new)
    print(f"Rule flags in calendar: {len(new)} added, {len(stale)} cleared")


def cmd_pull(a, cfg, sessions):
    from .icu import ICU
    today = dt.date.today()
    acts = ICU().activities(today - dt.timedelta(days=a.days), today)
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    keys = ["start_date_local", "type", "name", "distance", "moving_time", "average_heartrate",
            "icu_training_load", "total_elevation_gain", "icu_rpe", "feel", "description"]
    path = os.path.join(ROOT, "data", "activities.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for x in acts:
            w.writerow(x)
    print(f"{len(acts)} activities -> {path}")
    return 0


def cmd_adapt(a, cfg, sessions):
    from . import adapt
    from .icu import ICU
    adapt.run(sessions, cfg, ICU(), ROOT, dt.date.today(), a.apply)
    return 0


def cmd_actkeys(a, cfg, sessions):
    """Diagnostics: list an activity's fields matching a pattern (e.g. temp/weather)."""
    from .icu import ICU
    today = dt.date.today()
    acts = ICU().activities(today - dt.timedelta(days=3), today)
    if acts:
        x = acts[-1] if a.last else acts[0]
        for k, v in sorted(x.items()):
            if a.pattern.lower() in k.lower():
                print(k, "=", v)
    return 0


def cmd_review(a, cfg, sessions):
    from . import review
    from .icu import ICU
    review.run(sessions, cfg and ICU(), ROOT, dt.date.today(), a.days)
    return 0


def cmd_inspect(a, cfg, sessions):
    """Show how intervals.icu parsed a synced workout (steps it recognised)."""
    from .icu import ICU
    s = next(x for x in sessions if x.external_id == a.id)
    ev = next(e for e in ICU().events(s.date - dt.timedelta(days=7), s.date + dt.timedelta(days=7))
              if e.get("external_id") == a.id)
    doc = ev.get("workout_doc") or {}
    print("name:", ev.get("name"))
    print("moving_time:", ev.get("moving_time"), "distance:", ev.get("distance"), "load:", ev.get("icu_training_load"))
    print("description:\n" + (ev.get("description") or ""))
    print("workout_doc:", json.dumps(doc, indent=1)[:3000])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="runplan")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("preview"); sp.add_argument("--week", type=int)
    sc = sub.add_parser("check"); sc.add_argument("--history", action="store_true")
    ss = sub.add_parser("sync")
    ss.add_argument("--apply", action="store_true")
    ss.add_argument("--start"); ss.add_argument("--weeks", type=int)
    ss.add_argument("--reset-dates", action="store_true")
    ss.add_argument("--recreate", action="store_true", help="re-add workouts you deleted")
    su = sub.add_parser("pull"); su.add_argument("--days", type=int, default=120)
    sa = sub.add_parser("adapt"); sa.add_argument("--apply", action="store_true")
    si = sub.add_parser("inspect"); si.add_argument("--id", required=True)
    sr = sub.add_parser("review"); sr.add_argument("--days", type=int, default=10)
    sk = sub.add_parser("actkeys"); sk.add_argument("--pattern", default="temp"); sk.add_argument("--last", action="store_true")
    a = p.parse_args(argv)
    cfg, sessions = load_all()
    return {"preview": cmd_preview, "check": cmd_check, "sync": cmd_sync, "pull": cmd_pull, "adapt": cmd_adapt, "inspect": cmd_inspect, "review": cmd_review, "actkeys": cmd_actkeys}[a.cmd](a, cfg, sessions) or 0


if __name__ == "__main__":
    sys.exit(main())
