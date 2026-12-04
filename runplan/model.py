"""Plan model: turns plan YAML sessions into concrete steps with distances.

A session in the YAML is a compact description (e.g. intervals with wu/reps/cd).
`build_session` expands it into a list of Step objects that the renderer and the
rule checker both use, so the numbers on the watch and the numbers we check
always come from the same place.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
HARD_KINDS = {"intervals", "progressive", "hills", "race"}


@dataclass
class Step:
    label: str                 # warmup | rep | jog | cooldown | easy | finish | hill | strides | race
    km: float | None = None    # distance steps
    seconds: int | None = None # timed steps
    pace: tuple[str, str] | None = None  # ("4:10", "4:15") min/km
    note: str = ""
    est_km: float = 0.0        # estimated distance (timed steps)
    zone: str | None = None    # pace zone this step belongs to (for pace-trend tracking)
    target: int | None = None  # single target pace (s/km); the watch window is target +/- pace_window_s

    @property
    def dist(self) -> float:
        return self.km if self.km is not None else self.est_km


@dataclass
class Session:
    date: dt.date
    week: int
    day: str
    kind: str
    name: str
    steps: list[Step] = field(default_factory=list)
    strength: str | None = None
    external_id: str = ""
    hard: bool = False
    flat_from: float | None = None
    flat_to: float | None = None
    return_phase: bool = False
    purpose: str = ""          # "why this run" text (YAML override; otherwise generated)
    fixed: bool = False        # paces deliberately capped (e.g. injury return): no tracking or shifts
    week_notes: dict = field(default_factory=dict)

    @property
    def km(self) -> float:
        return round(sum(s.dist for s in self.steps), 1)

    @property
    def is_run(self) -> bool:
        return bool(self.steps)

    @property
    def turnaround(self) -> float:
        return round(sum(s.dist for s in self.steps) / 2, 1)


def pace_to_sec(p: str) -> int:
    m, s = p.strip().split(":")
    return int(m) * 60 + int(s)


def sec_to_pace(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def resolve_pace(spec, zones: dict) -> tuple[str, str] | None:
    """'T' -> zone range; 'T+5' -> zone shifted 5 s/km slower; '4:10-4:15' -> literal."""
    if spec is None:
        return None
    spec = str(spec).strip()
    if "-" in spec and ":" in spec.split("-")[0]:
        a, b = spec.split("-")
        return (a.strip(), b.strip())
    shift = 0
    for sign in ("+", "-"):
        if sign in spec:
            spec, n = spec.split(sign)
            shift = int(n) * (1 if sign == "+" else -1)
    lo, hi = zones[spec]
    return (sec_to_pace(pace_to_sec(lo) + shift), sec_to_pace(pace_to_sec(hi) + shift))


def zone_of(spec, zones: dict) -> str | None:
    """Zone name for a pace spec: the named zone, or the zone whose midpoint is nearest a literal range."""
    if spec is None:
        return None
    spec = str(spec).strip()
    base = spec.split("+")[0].split("-")[0] if ":" not in spec else None
    if base in zones:
        return base
    lo, hi = spec.split("-")
    mid = (pace_to_sec(lo) + pace_to_sec(hi)) / 2
    return min(zones, key=lambda z: abs(mid - sum(pace_to_sec(x) for x in zones[z]) / 2))


def shift_for(zone: str | None, date: dt.date, settings: dict) -> int:
    """Total accepted pace shift (s/km, negative = faster) for a zone on a date."""
    return sum(int(x["sec"]) for x in settings.get("pace_shifts") or []
               if x["zone"] == zone and date >= dt.date.fromisoformat(str(x["from"])))


def build_session(week: int, week_start: dt.date, day: str, spec: dict, settings: dict) -> Session:
    zones = settings["zones"]
    jog_kmpm = settings.get("jog_km_per_min", 0.16)
    kind = spec["kind"]
    date = week_start + dt.timedelta(days=DAYS[day])
    sess = Session(date=date, week=week, day=day, kind=kind, name=spec.get("name", ""),
                   strength=spec.get("strength"),
                   external_id=spec.get("id", f"b{settings.get('block', 1)}-w{week:02d}-{day}"))
    st = sess.steps

    def jog(sec):
        if spec.get("rest") == "walk":  # walking recovery (fast reps): fuller recovery, better rep quality
            return Step("jog", seconds=sec, est_km=round(sec / 60 * 0.09, 2), note="walk")
        return Step("jog", seconds=sec, est_km=round(sec / 60 * jog_kmpm, 2))

    def hill_recovery(sec):
        # Walk the first 30 s, then jog back down; the jog takes about as long as the rep,
        # so recovery = walk 30 s + jog (rep length).
        sec = 30 + spec["rep_s"]
        w = min(30, sec)
        out = [Step("walk", seconds=w, est_km=round(w / 60 * 0.09, 2), note="walk")]
        if sec > w:
            out.append(Step("jog", seconds=sec - w, est_km=round((sec - w) / 60 * 0.12, 2), note="jog back down"))
        return out

    if kind in ("easy", "long", "trail"):
        main = spec["km"] - spec.get("finish", {}).get("km", 0)
        st.append(Step("easy" if kind != "trail" else "trail", km=main,
                       pace=resolve_pace("E", zones) if (kind != "trail" and settings.get("easy_targets")) else None,
                       note="by feel, no pace target" if kind == "trail" else ""))
        if "finish" in spec:
            f = spec["finish"]
            st.append(Step("finish", km=f["km"], pace=resolve_pace(f["pace"], zones)))
            sess.hard = f["pace"] in ("T", "I", "RP", "R") and f["km"] >= 6
            sess.flat_from, sess.flat_to = round(spec["km"] - f["km"], 1), float(spec["km"])
        if "strides" in spec:
            n = spec["strides"]
            st.append(Step("strides", seconds=20 * n + 60 * (n - 1),
                           est_km=round(n * 0.1 + (n - 1) * 60 / 60 * jog_kmpm, 2),
                           note=f"{n} x 20 s relaxed-fast, 60 s easy between"))
    elif kind in ("intervals", "progressive"):
        dists = spec["rep_km"] if isinstance(spec["rep_km"], list) else [spec["rep_km"]] * spec["reps"]
        reps = len(dists)
        paces = spec["pace"] if isinstance(spec["pace"], list) else [spec["pace"]] * reps
        st.append(Step("warmup", km=spec["wu"]))
        for i in range(reps):
            st.append(Step("rep", km=dists[i], pace=resolve_pace(paces[i], zones)))
            # Recovery after every rep, including the last.
            final_rest = date >= dt.date.fromisoformat(str(settings.get("final_rest_from", "2000-01-01")))
            if i < reps - 1 or final_rest:
                st.append(jog(spec["rest_s"]))
        st.append(Step("cooldown", km=spec["cd"]))
        sess.hard = True
        sess.flat_from = spec["wu"]
        sess.flat_to = round(sum(s.dist for s in st) - spec["cd"], 1)
    elif kind == "hills":
        reps = spec["reps"]
        st.append(Step("warmup", km=spec["wu"]))
        st.append(Step("tohill", seconds=30, est_km=0.1, note="press lap at base of hill"))
        for i in range(reps):
            st.append(Step("hill", seconds=spec["rep_s"], est_km=round(spec["rep_s"] / 60 * 0.24, 2),
                           note=spec.get("effort", "hard uphill")))
            st.extend(hill_recovery(spec["rest_s"]))
        st.append(Step("cooldown", km=spec["cd"]))
        sess.hard = True
    elif kind == "combo":  # threshold blocks with hill reps between: T | hills | T | hills | T
        st.append(Step("warmup", km=spec["wu"]))
        for b in range(spec["blocks"]):
            st.append(Step("rep", km=spec["t_km"], pace=resolve_pace(spec["t_pace"], zones)))
            if b < spec["blocks"] - 1:
                st.append(Step("tohill", seconds=30, est_km=0.1, note="press lap at base of hill"))
                for _ in range(spec["hill_reps"]):
                    st.append(Step("hill", seconds=spec["rep_s"], est_km=round(spec["rep_s"] / 60 * 0.24, 2),
                                   note="hard uphill"))
                    st.extend(hill_recovery(spec["rest_s"]))
        st.append(Step("cooldown", km=spec["cd"]))
        sess.hard = True
    elif kind == "race":
        st.append(Step("warmup", km=spec["wu"]))
        st.append(Step("race", km=spec["race_km"], pace=resolve_pace(spec["pace"], zones) if spec.get("pace") else None,
                       note=spec.get("effort", "")))
        st.append(Step("cooldown", km=spec["cd"]))
        sess.hard = spec.get("hard", True)
    elif kind == "strength":
        pass
    else:
        raise ValueError(f"unknown session kind {kind!r} (week {week} {day})")
    # Tag paced steps with their zone and apply any accepted pace shifts (Runna-style adjustments).
    sess.fixed = bool(spec.get("fixed"))
    sess.purpose = spec.get("purpose", "")
    specs = [] if sess.fixed else _pace_specs(spec)
    paced = [x for x in st if x.pace]
    for step, ps in zip(paced, specs):
        step.zone = zone_of(ps, zones)
        sh = shift_for(step.zone, date, settings)
        if sh:
            step.pace = (sec_to_pace(pace_to_sec(step.pace[0]) + sh), sec_to_pace(pace_to_sec(step.pace[1]) + sh))
    # Single target pace (midpoint of the range) with a +/- window for the watch alerts.
    win = settings.get("pace_window_s")
    if win:
        for step in st:
            if step.pace:
                step.target = round((pace_to_sec(step.pace[0]) + pace_to_sec(step.pace[1])) / 2)
                step.pace = (sec_to_pace(step.target - win), sec_to_pace(step.target + win))
    return sess


def _pace_specs(spec: dict) -> list:
    """Pace specs in the same order as paced steps are created above."""
    k = spec["kind"]
    if k in ("easy", "long", "trail"):
        return [spec["finish"]["pace"]] if "finish" in spec else []
    if k in ("intervals", "progressive"):
        n = len(spec["rep_km"]) if isinstance(spec["rep_km"], list) else spec["reps"]
        return spec["pace"] if isinstance(spec["pace"], list) else [spec["pace"]] * n
    if k == "combo":
        return [spec["t_pace"]] * spec["blocks"]
    if k == "race":
        return [spec["pace"]] if spec.get("pace") else []
    return []


def load_plan(plan: dict, settings: dict) -> list[Session]:
    out = []
    for w in plan["weeks"]:
        start = dt.date.fromisoformat(str(w["start"]))
        for day, spec in w["days"].items():
            s = build_session(w["week"], start, day, spec, {**settings, "block": plan.get("block", 1)})
            s.return_phase = bool(w.get("return_phase"))
            s.week_notes = {k: w[k] for k in ("nordics", "note") if k in w}
            out.append(s)
    return sorted(out, key=lambda s: s.date)
