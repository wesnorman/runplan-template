"""Runna-style pace adaptation.

After each paced session, compare the paced laps with their targets. If the last 3 sessions for a zone
were all clearly faster (or slower) than the target range, suggest shifting that zone, and post the
suggestion as a note in the intervals.icu calendar. Rename the note to ACCEPT or REJECT (or delete it
to reject); the daily job applies the answer. Accepted shifts are written to plan/athlete.yaml and the
next sync updates every future workout in that zone.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import statistics as stats

from .model import Session, pace_to_sec, sec_to_pace, shift_for

ZONE_NAMES = {"E": "easy", "S": "steady", "T": "threshold", "I": "VO2/5k", "RP": "5k race pace", "R": "fast reps"}
THRESH_S = 3        # a session counts as off-target if its median rep is >= 3 s/km outside the range
SESSIONS_NEEDED = 3
MAX_SHIFT = 5       # s/km per suggestion
TRACKED = {"intervals", "progressive", "combo", "long"}


def observe(sess: Session, intervals: list[dict]) -> list[dict]:
    """Match an activity's laps to the session's paced steps; return per-rep deviations (s/km)."""
    from .review import align
    if not any(st.pace and st.zone for st in sess.steps) or not intervals:
        return []
    pairs = [(st, iv) for iv, st in align(sess, intervals) if st is not None and st.pace and st.zone]
    out = []
    for s, iv in pairs:
        v = iv.get("average_speed")
        if not v:
            continue
        actual = 1000 / v
        lo, hi = sorted((pace_to_sec(s.pace[0]), pace_to_sec(s.pace[1])))
        dev = actual - lo if actual < lo else (actual - hi if actual > hi else 0.0)
        out.append({"zone": s.zone, "actual": round(actual, 1), "target": f"{s.pace[0]}-{s.pace[1]}", "dev": round(dev, 1)})
    return out


def collect(sessions: list[Session], icu, today: dt.date, days: int = 60) -> list[dict]:
    oldest = today - dt.timedelta(days=days)
    by_id = {s.external_id: s for s in sessions}
    ev_ext = {e["id"]: e.get("external_id") for e in icu.events(oldest, today) if e.get("external_id")}
    obs = []
    for a in icu.activities(oldest, today):
        if "Run" not in (a.get("type") or ""):
            continue
        sess = by_id.get(ev_ext.get(a.get("paired_event_id")))
        if sess is None:  # not paired: fall back to the planned session on that date
            d = a["start_date_local"][:10]
            sess = next((s for s in sessions if str(s.date) == d and s.is_run), None)
        if not sess or sess.fixed or sess.kind not in TRACKED:
            continue
        for o in observe(sess, icu.activity_intervals(a["id"])):
            obs.append({**o, "date": a["start_date_local"][:10], "session": sess.external_id,
                        "rpe": a.get("icu_rpe"),
                        "temp": a.get("average_weather_temp") if a.get("average_weather_temp") is not None
                        else (a.get("average_temp") - 3 if a.get("average_temp") is not None else None)})
    return obs


def suggest(obs: list[dict], state: dict, cfg: dict, today: dt.date) -> list[dict]:
    """One suggestion per zone whose last 3 sessions (since the last decision) agree."""
    out = []
    for zone in sorted({o["zone"] for o in obs}):
        if zone in state.get("pending", {}):
            continue
        since = state.get("decided", {}).get(zone, "0000")
        sess = {}
        for o in obs:
            if o["zone"] == zone and o["date"] > since:
                sess.setdefault((o["date"], o["session"]), []).append(o)
        last = sorted(sess.items())[-SESSIONS_NEEDED:]
        if len(last) < SESSIONS_NEEDED:
            continue
        meds = [stats.median(x["dev"] for x in reps) for _, reps in last]
        rpes = [r["rpe"] for _, reps in last for r in reps[:1] if r["rpe"]]
        if all(m <= -THRESH_S for m in meds):
            if rpes and stats.mean(rpes) >= 8:
                continue  # fast, but it took a big effort: don't speed the zone up
            shift = max(-MAX_SHIFT, round(stats.median(meds)))
        elif all(m >= THRESH_S for m in meds):
            shift = min(MAX_SHIFT, round(stats.median(meds)))
        else:
            continue
        lo, hi = cfg["zones"][zone]
        cur = shift_for(zone, today + dt.timedelta(days=1), cfg)
        old = (sec_to_pace(pace_to_sec(lo) + cur), sec_to_pace(pace_to_sec(hi) + cur))
        new = (sec_to_pace(pace_to_sec(old[0]) + shift), sec_to_pace(pace_to_sec(old[1]) + shift))
        out.append({"zone": zone, "sec": shift, "old": old, "new": new, "created": str(today),
                    "sessions": [d for (d, _), _ in last], "meds": meds, "rpe": rpes,
                    "temps": [reps[0]["temp"] for _, reps in last]})
    return out


def note_for(sg: dict) -> dict:
    z = sg["zone"]
    faster = sg["sec"] < 0
    lines = [
        f"Your last {len(sg['sessions'])} {ZONE_NAMES.get(z, z)} sessions ({', '.join(sg['sessions'])}) were "
        f"{'faster' if faster else 'slower'} than target by a median of "
        + ", ".join(f"{abs(m):.0f}" for m in sg["meds"]) + " s/km.",
        f"Suggestion: {ZONE_NAMES.get(z, z)} {sg['old'][0]}-{sg['old'][1]} -> {sg['new'][0]}-{sg['new'][1]} /km "
        f"for all future sessions.",
    ]
    if sg["rpe"]:
        lines.append(f"RPE on those sessions: {', '.join(str(r) for r in sg['rpe'])}.")
    temps = [t for t in sg["temps"] if t]
    if not faster and temps:
        lines.append(f"Temps: {', '.join(f'{t:.0f}' for t in temps)} C - if heat explains it, REJECT.")
    lines.append("To answer: rename this note to start with ACCEPT or REJECT (deleting it = reject). "
                 "Or tell Claude in chat.")
    return {"category": "NOTE", "external_id": f"pace-sugg-{z}", "start_date_local": f"{sg['created']}T00:00:00",
            "name": f"Pace suggestion: {ZONE_NAMES.get(z, z)} {sg['old'][0]}-{sg['old'][1]} -> "
                    f"{sg['new'][0]}-{sg['new'][1]} (rename ACCEPT/REJECT)",
            "description": "\n".join(lines)}


def append_shift(athlete_yaml: str, sg: dict, effective: dt.date):
    line = (f'  - {{zone: {sg["zone"]}, sec: {sg["sec"]}, from: {effective}, '
            f'note: "suggested {sg["created"]} from {", ".join(sg["sessions"])}"}}\n')
    with open(athlete_yaml, "a") as f:
        f.write(line)


def run(sessions, cfg, icu, root: str, today: dt.date, apply: bool) -> None:
    state_path = os.path.join(root, "data", "suggestions.json")
    state = json.load(open(state_path)) if os.path.exists(state_path) else {"pending": {}, "decided": {}, "log": []}
    existing = {e.get("external_id"): e for e in icu.events(today - dt.timedelta(days=60), today + dt.timedelta(days=1))
                if (e.get("external_id") or "").startswith("pace-sugg-")}

    # 1. answers to pending suggestions
    for zone, sg in list(state["pending"].items()):
        ev = existing.get(f"pace-sugg-{zone}")
        name = (ev or {}).get("name", "").strip().upper()
        verdict = "accept" if name.startswith("ACCEPT") else "reject" if (ev is None or name.startswith("REJECT")) else None
        if not verdict:
            continue
        print(f"{zone}: suggestion {verdict}ed")
        if apply:
            if verdict == "accept":
                append_shift(os.path.join(root, "plan", "athlete.yaml"), sg, today + dt.timedelta(days=1))
            if ev:
                icu.delete_events([f"pace-sugg-{zone}"])
            state["decided"][zone] = str(today)
            state["log"].append({**sg, "verdict": verdict, "decided": str(today)})
            del state["pending"][zone]

    # 2. new suggestions
    obs = collect(sessions, icu, today)
    print(f"{len(obs)} paced reps tracked")
    for sg in suggest(obs, state, cfg, today):
        print(f"suggest {sg['zone']}: {sg['old']} -> {sg['new']}")
        if apply:
            icu.create_events([note_for(sg)])
            state["pending"][sg["zone"]] = sg
    if apply:
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        json.dump(state, open(state_path, "w"), indent=1)
