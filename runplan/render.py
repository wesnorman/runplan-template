"""Render sessions as intervals.icu workout text + a route summary.

Syntax notes (intervals.icu workout builder):
  - steps start with "-"; "m" means minutes, distances use km
  - absolute pace: "- 2km 4:10-4:15/km Pace" (units given explicitly)
  - repeats: "Main Set 3x" header, blank line before and after the block
  - text before the duration becomes the step label shown on the watch
Pace targets only reach Garmin if a run threshold pace is set in intervals.icu.
"""
from __future__ import annotations

from .model import Session, Step, sec_to_pace

DAY_NAMES = {"mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat", "sun": "Sun"}


def fmt_time(sec: int) -> str:
    """Timed steps in seconds (e.g. 90s, 120s). 'm' is easily read as metres, and intervals.icu
    doesn't parse 'min' (tested 1 Dec 2026: such steps were silently dropped)."""
    return f"{int(sec)}s"


def fmt_km(km: float) -> str:
    return f"{km:g}km"


def step_line(s: Step, label: str = "") -> str:
    dur = fmt_km(s.km) if s.km is not None else fmt_time(s.seconds)
    tgt = f" {s.pace[0]}-{s.pace[1]}/km Pace" if s.pace else ""
    lab = f"{label} " if label else ""
    return f"- {lab}{dur}{tgt}"


def workout_text(sess: Session) -> str:
    st = sess.steps
    if not st:
        return ""
    lines: list[str] = []
    k = sess.kind
    if k in ("easy", "long", "trail"):
        main = st[0]
        lines += ["Main Set", step_line(main, "Trail by feel" if k == "trail" else "Easy")]
        for s in st[1:]:
            if s.label == "finish":
                lines += [step_line(s, "Finish")]
            elif s.label == "strides":
                n = int(round((s.seconds + 60) / 80))
                lines += ["", f"Strides {n}x", "- Stride 20s", "- Easy 1m", ""]
        return "\n".join(lines).strip() + "\n"

    wu, cd, mid = st[0], st[-1], st[1:-1]
    lines += ["Warmup", step_line(wu, "Easy"), ""]
    if k in ("intervals", "progressive"):
        reps = [s for s in mid if s.label == "rep"]
        jogs = [s for s in mid if s.label == "jog"]
        same = len({s.pace for s in reps}) == 1
        if same and len(reps) > 2 and len(jogs) == len(reps):
            rest_label = "Walk" if jogs[0].note == "walk" else "Jog slowly"
            lines += [f"Main Set {len(reps)}x", step_line(reps[0]), step_line(jogs[0], rest_label), ""]
        elif same and len(reps) > 2:
            # older shape: (n-1) x [rep + jog] then the final rep
            rest_label = "Walk" if jogs[0].note == "walk" else "Jog slowly"
            lines += [f"Main Set {len(reps) - 1}x", step_line(reps[0]), step_line(jogs[0], rest_label), "",
                      "Last rep", step_line(reps[-1]), ""]
        else:
            lines += ["Main Set"]
            for s in mid:
                lines.append(step_line(s, ("Walk" if s.note == "walk" else "Jog slowly") if s.label == "jog" else ""))
            lines.append("")
    elif k == "hills":
        if mid and mid[0].label == "tohill":
            lines += ["Run to hill", f"- Press lap at base of hill {fmt_time(mid[0].seconds)}", ""]
            mid = mid[1:]
        hills = [x for x in mid if x.label == "hill"]
        per = len(mid) // len(hills)
        block = [step_line(mid[0], "Hard uphill")] + [step_line(x, "Walk" if x.label == "walk" else "Jog down") for x in mid[1:per]]
        lines += [f"Hills {len(hills)}x"] + block + [""]
    elif k == "combo":
        i, blk = 0, 0
        while i < len(mid):
            s = mid[i]
            if s.label == "tohill":
                lines += ["Run to hill", f"- Press lap at base of hill {fmt_time(s.seconds)}", ""]
                i += 1
                continue
            if s.label == "rep":
                blk += 1
                lines += [f"Threshold {blk}", step_line(s), ""]
                i += 1
            else:
                n, start = 0, i
                while i < len(mid) and mid[i].label in ("hill", "jog", "walk"):
                    n += mid[i].label == "hill"; i += 1
                grp = mid[start:i]
                per = len(grp) // n
                block = [step_line(grp[0], "Hard uphill")] + [step_line(x, "Walk" if x.label == "walk" else "Jog down") for x in grp[1:per]]
                lines += [f"Hills {n}x"] + block + [""]
    elif k == "race":
        r = mid[0]
        lines += ["Race", step_line(r, "Race"), ""]
    lines += ["Cooldown", step_line(cd, "Easy")]
    return "\n".join(lines) + "\n"


def route_note(sess: Session) -> str:
    parts = [f"{sess.km:g} km"]
    if sess.kind in ("intervals", "progressive", "combo"):
        parts.append(f"turn {sess.turnaround:g}")
    if sess.flat_from is not None:
        parts.append(f"flat {sess.flat_from:g}-{sess.flat_to:g}")
    if sess.kind == "combo":
        parts.append("T blocks flat, hill mid-route")
    if sess.kind == "hills":
        hill = next(x for x in sess.steps if x.label == "hill")
        parts.append(f"hill >= {int(round(hill.est_km * 1000, -1))} m at 5-8%")
    return " · ".join(parts)


def target_note(sess: Session) -> str:
    """Target pace(s) for the name: '@ 4:12' for uniform reps, '@ 3:32/3:52/3:57' for pyramids etc.
    The watch alert window (target +/- 5 s) lives in the steps."""
    tg = [st.target for st in sess.steps if st.target and st.label in ("rep", "finish", "race")]
    if not tg:
        return ""
    uniq = list(dict.fromkeys(tg))
    if len(uniq) == 1:
        return f" @ {sec_to_pace(uniq[0])}"
    half = uniq if len(uniq) <= 3 else uniq[: (len(uniq) + 1) // 2]
    return " @ " + "/".join(sec_to_pace(t) for t in half)


def event_name(sess: Session) -> str:
    return f"W{sess.week} {DAY_NAMES[sess.day]} · {sess.name}{target_note(sess)} · {route_note(sess)}"


def strength_text(kind: str, week_notes: dict) -> str:
    base = {
        "A": "Strength A: go heavy on squats, Bulgarian split squats, calf raises and hip/glute work. Hinges (deadlift/RDL) moderate at 70-80%. No Nordics (Thursday quality next).",
        "B": "Strength B (posterior chain): RDL/deadlift, hamstring work, Nordics.",
        "A-light": "Strength A (light, race week): no heavy lifts, no Nordics.",
    }[kind]
    nordic = week_notes.get("nordics")
    return base + (f"\nNordics: {nordic}" if nordic and kind.startswith("B") else "")
