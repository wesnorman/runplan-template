"""Plan guardrails. All findings are warnings: they flag a rule break, they never block a sync.
The athlete decides whether to follow them.

Rules (see docs/PHILOSOPHY.md for the reasoning and sources):
  R1 single-run spike: no run > 110% of the longest run in the previous 30 days
     (Garmin-RUNSAFE, Frandsen et al., BJSM 2025). Actual runs + planned runs + reference run.
  R2 hard-session cap: return-phase weeks max 2 hard sessions; otherwise max 3
     (2 quality + long run / race).
  R3 spacing: no hard sessions on consecutive days.
  R4 no hard session the day after heavy strength (strength B).
  R5 soft weekly check: weekly km > 125% of the biggest of the previous 3 weeks -> warn.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass

from .model import Session


@dataclass
class Finding:
    level: str  # warn (rules never block)
    rule: str
    date: dt.date
    msg: str

    def __str__(self):
        return f"[{self.level.upper()}] {self.rule} {self.date:%a %d %b}: {self.msg}"


def check(sessions: list[Session], history: list[tuple[dt.date, float]], cfg: dict,
          today: dt.date | None = None) -> list[Finding]:
    rules = cfg.get("rules", {})
    spike = rules.get("single_run_max_ratio", 1.10)
    window = rules.get("window_days", 30)
    out: list[Finding] = []
    today = today or dt.date.min

    # R1 – planned runs on/after today are checked against actual history before today
    runs = [(d, km, "actual") for d, km in history if d < today]
    ref = cfg.get("reference_run")
    if ref:
        runs.append((dt.date.fromisoformat(str(ref["date"])), float(ref["km"]), "reference"))
    for s in sessions:
        if not s.is_run or s.date < today:
            continue
        prior = [km for d, km, _ in runs if 0 < (s.date - d).days <= window]
        if prior:
            cap = max(prior) * spike
            if s.km > cap + 1e-6:
                out.append(Finding("warn", "R1 single-run spike", s.date,
                                   f"{s.km:g} km > {cap:.1f} km cap (longest in last {window} d: {max(prior):g} km)"))
        runs.append((s.date, s.km, "plan"))

    by_week = defaultdict(list)
    for s in sessions:
        by_week[s.date - dt.timedelta(days=s.date.weekday())].append(s)

    # R2
    for wk, ss in by_week.items():
        hard = [s for s in ss if s.hard]
        cap = 2 if any(s.return_phase for s in ss) else 3
        if len(hard) > cap:
            out.append(Finding("warn", "R2 hard-session cap", wk, f"{len(hard)} hard sessions (max {cap})"))

    # R3 + R4
    by_date = {s.date: s for s in sessions}
    for s in sessions:
        prev = by_date.get(s.date - dt.timedelta(days=1))
        if s.hard and prev and prev.hard:
            out.append(Finding("warn", "R3 back-to-back hard", s.date, f"follows hard session on {prev.date:%a}"))
        if s.hard and prev and (prev.strength or "").startswith("B"):
            out.append(Finding("warn", "R4 hard after heavy strength", s.date, "day after strength B"))

    # R7 - whole-km distances for easy/long runs (21.1/42.2 excepted); turn off with rules.whole_km: false
    for s in (sessions if rules.get("whole_km", True) else []):
        if s.kind in ("easy", "long", "trail") and s.steps:
            plan_km = s.steps[0].km + sum(x.km for x in s.steps[1:] if x.label == "finish")
            if abs(plan_km - round(plan_km)) > 1e-6 and round(plan_km, 1) not in (21.1, 42.2):
                out.append(Finding("warn", "R7 non-integer distance", s.date, f"{plan_km:g} km"))

    # R5
    weeks = sorted(by_week)
    totals = {w: sum(s.km for s in by_week[w]) for w in weeks}
    for i, w in enumerate(weeks):
        prev3 = [totals[x] for x in weeks[max(0, i - 3):i]]
        if prev3 and totals[w] > max(prev3) * rules.get("weekly_soft_ratio", 1.25):
            out.append(Finding("warn", "R5 weekly jump", w, f"{totals[w]:.0f} km vs max {max(prev3):.0f} km in prior 3 weeks"))
    return sorted(out, key=lambda f: f.date)


def week_table(sessions: list[Session]) -> list[tuple[int, dt.date, float, float]]:
    by = defaultdict(list)
    for s in sessions:
        by[s.week].append(s)
    rows = []
    for w in sorted(by):
        ss = by[w]
        d0 = min(s.date for s in ss)
        rows.append((w, d0 - dt.timedelta(days=d0.weekday()), round(sum(s.km for s in ss), 1), max(s.km for s in ss)))
    return rows
