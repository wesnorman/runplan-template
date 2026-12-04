"""Lap-by-lap run reviews.

For each recent run, pull its laps from intervals.icu, line them up with the planned workout steps,
and write a markdown review to data/reviews/<date>-<slug>.md (pace vs target, HR, rep consistency).
Claude reads these from the repo, so feedback doesn't need screenshots.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import statistics as stats

from .model import Session, pace_to_sec, sec_to_pace

ICON = {"in": "on target", "fast": "fast", "slow": "slow"}


def _pace(v):
    return sec_to_pace(1000 / v) if v else "-"


def _fmt_time(sec):
    if not sec:
        return "-"
    m, s = divmod(int(round(sec)), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def merge(group: list[dict]) -> dict:
    """Combine consecutive laps into one (distance/time summed, HR time-weighted)."""
    dist = sum(l.get("distance") or 0 for l in group)
    t = sum(l.get("moving_time") or l.get("elapsed_time") or 0 for l in group)
    hr_w = [(l.get("average_heartrate"), l.get("moving_time") or l.get("elapsed_time") or 0) for l in group]
    hr_w = [(h, w) for h, w in hr_w if h and w]
    return {"distance": dist, "moving_time": t, "average_speed": dist / t if t else None,
            "average_heartrate": round(sum(h * w for h, w in hr_w) / sum(w for _, w in hr_w)) if hr_w else None,
            "max_heartrate": max((l.get("max_heartrate") or 0 for l in group), default=0) or None,
            "laps": len(group)}


def align(sess: Session | None, laps: list[dict]) -> list[tuple[dict, object]]:
    """Pair laps with planned steps. Garmin auto-laps (e.g. every 1 km) inside a step are merged back
    into that step by accumulating laps until the step's distance (or duration) is reached."""
    laps = [l for l in laps if (l.get("distance") or 0) >= 30]  # drop stray tiny laps
    if not sess or not sess.steps:
        return [(lap, None) for lap in laps]
    out, i = [], 0
    for st in sess.steps:
        if i >= len(laps):
            break
        group, d, t = [], 0.0, 0.0
        while i < len(laps):
            lap = laps[i]
            group.append(lap); i += 1
            d += (lap.get("distance") or 0) / 1000
            t += lap.get("moving_time") or lap.get("elapsed_time") or 0
            if st.km is not None and d >= st.km * 0.9:
                break
            if st.km is None and st.seconds and t >= st.seconds * 0.85:
                break
        out.append((merge(group), st))
    out += [(lap, None) for lap in laps[i:]]
    return out


def verdict(actual_s: float, pace: tuple[str, str]) -> tuple[str, float]:
    lo, hi = sorted((pace_to_sec(pace[0]), pace_to_sec(pace[1])))
    if actual_s < lo:
        return "fast", actual_s - lo
    if actual_s > hi:
        return "slow", actual_s - hi
    return "in", 0.0


def review_md(act: dict, sess: Session | None, laps: list[dict], purpose: str = "") -> str:
    date = act["start_date_local"][:10]
    km = (act.get("distance") or 0) / 1000
    mt = act.get("moving_time") or 0
    lines = [f"# {date} - {act.get('name', 'Run')}", ""]
    lines.append(f"- Actual: {km:.2f} km, {_fmt_time(mt)} moving, {sec_to_pace(mt / km) if km else '-'}/km avg, "
                 f"HR {act.get('average_heartrate') or '-'} avg / {act.get('max_heartrate') or '-'} max, "
                 f"+{act.get('total_elevation_gain') or 0:.0f} m")
    extras = [f"{k} {act[k]}" for k in ("icu_rpe", "feel") if act.get(k) is not None]
    # Wrist sensor reads warm (body heat): prefer intervals.icu weather data when available.
    if act.get("average_weather_temp") is not None:
        extras.append(f"air temp {act['average_weather_temp']:.0f} C (weather)"
                      + (f", feels like {act['average_feels_like']:.0f} C" if act.get("average_feels_like") is not None else ""))
    elif act.get("average_temp") is not None:
        extras.append(f"watch temp {act['average_temp']:.0f} C (reads a few degrees high)")
    if extras:
        lines.append("- " + ", ".join(e.replace("icu_rpe", "RPE") for e in extras))
    if sess:
        lines.append(f"- Planned: W{sess.week} {sess.day.title()} - {sess.name} - {sess.km:g} km")
    else:
        lines.append("- Planned: none matched (unplanned run)")
    if act.get("description"):
        lines.append(f"- Your notes: {act['description'].strip()}")
    segs = segments(sess, laps)
    lines += ["", f"![pace chart]({{svg}})", ""] if segs else []
    lines += ["", "| # | Step | Target | Dist km | Time | Pace | HR avg/max | Verdict |", "|---|---|---|---|---|---|---|---|"]
    reps = []
    for i, (lap, st) in enumerate(align(sess, laps), 1):
        v = lap.get("average_speed")
        actual = 1000 / v if v else None
        tgt, verd = "-", ""
        if st is not None and st.pace and actual:
            tgt = f"{st.pace[0]}-{st.pace[1]}"
            kind, dev = verdict(actual, st.pace)
            verd = ICON[kind] + (f" ({dev:+.0f} s/km)" if dev else "")
            reps.append((actual, kind, dev, lap.get("average_heartrate")))
        label = st.label if st is not None else (lap.get("type") or "").lower() or "lap"
        if lap.get("laps", 1) > 1:
            label += f" ({lap['laps']} laps)"
        lines.append(f"| {i} | {label} | {tgt} | {(lap.get('distance') or 0) / 1000:.2f} | "
                     f"{_fmt_time(lap.get('moving_time') or lap.get('elapsed_time'))} | {_pace(v)} | "
                     f"{lap.get('average_heartrate') or '-'}/{lap.get('max_heartrate') or '-'} | {verd} |")
    if reps:
        paces = [r[0] for r in reps]
        hrs = [r[3] for r in reps if r[3]]
        n_in = sum(r[1] == "in" for r in reps)
        lines += ["", "**Paced reps summary**", "",
                  f"- {n_in}/{len(reps)} reps in target range; median miss "
                  f"{stats.median(r[2] for r in reps):+.0f} s/km (negative = fast)",
                  f"- Fastest {sec_to_pace(min(paces))}, slowest {sec_to_pace(max(paces))}, "
                  f"first {sec_to_pace(paces[0])} -> last {sec_to_pace(paces[-1])}"]
        if len(hrs) >= 2:
            lines.append(f"- HR first rep {hrs[0]:.0f} -> last rep {hrs[-1]:.0f} (drift {hrs[-1] - hrs[0]:+.0f})")
    if purpose:
        lines += ["", f"_Session purpose: {purpose.removeprefix('Purpose: ')}_"]
    return "\n".join(lines) + "\n"


KIND = {"warmup": "wucd", "cooldown": "wucd", "easy": "wucd", "trail": "wucd", "jog": "rest", "walk": "rest", "tohill": "wucd",
        "rep": "paced", "finish": "paced", "race": "paced", "hill": "paced", "strides": "paced"}
COLORS = {"wucd": "#1D9E75", "paced": "#7F77DD", "rest": "#EF9F27"}
TARGET = "#D85A30"


def segments(sess: Session | None, laps: list[dict]) -> list[dict]:
    """One entry per merged step: kind, km, pace (s/km), target (s/km) for the chart."""
    out = []
    pairs = align(sess, laps)
    # Easy/long runs with no paced steps: chart each lap (e.g. 1 km splits) rather than one big bar.
    if sess is not None and not any(st is not None and st.pace for _, st in pairs):
        raw = [l for l in laps if (l.get("distance") or 0) >= 30]
        if len(raw) > 1:
            pairs = [(l, None) for l in raw]
    for lap, st in pairs:
        v, d = lap.get("average_speed"), (lap.get("distance") or 0) / 1000
        if not v or d <= 0:
            continue
        tgt = None
        if st is not None and st.pace:
            tgt = sorted((pace_to_sec(st.pace[0]), pace_to_sec(st.pace[1])))
        kind = KIND.get(st.label, "wucd") if st is not None else "wucd"
        out.append({"label": st.label if st is not None else "lap", "kind": kind, "km": round(d, 3),
                    "pace": round(1000 / v, 1), "target": tgt})
    return out


def chart_svg(segs: list[dict], title: str = "") -> str:
    """Bar chart: width = distance, height = pace (faster = taller), dashed target window on paced steps."""
    W, H, L, R, T, B = 380, 330, 52, 370, 30, 250
    paces = [x["pace"] for x in segs] + [t for x in segs if x["target"] for t in x["target"]]
    top = (int(min(paces)) // 15) * 15 - 15
    bot = -(-int(max(paces)) // 15) * 15 + 15
    y = lambda p: T + (p - top) / (bot - top) * (B - T)
    total = sum(x["km"] for x in segs)
    sx = lambda k: L + k / total * (R - L)
    ink, muted, grid = "#52514e", "#898781", "#e1e0d9"
    o = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-family="sans-serif" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    if title:
        o.append(f'<text x="{L}" y="16" fill="{ink}" font-size="13">{title}</text>')
    step = 15 if bot - top <= 120 else 30
    for p in range(top, bot + 1, step):
        o.append(f'<line x1="{L}" y1="{y(p):.1f}" x2="{R}" y2="{y(p):.1f}" stroke="{grid}"/>')
        o.append(f'<text x="{L - 5}" y="{y(p) + 4:.1f}" text-anchor="end" fill="{muted}">{sec_to_pace(p)}</text>')
    k = 0.0
    for x in segs:
        x0, x1 = sx(k) + 0.8, sx(k + x["km"]) - 0.8
        k += x["km"]
        o.append(f'<rect x="{x0:.1f}" y="{y(x["pace"]):.1f}" width="{max(x1 - x0, 1):.1f}" '
                 f'height="{B - y(x["pace"]):.1f}" rx="2" fill="{COLORS[x["kind"]]}"/>')
        if x["target"]:
            lo, hi = x["target"]
            o.append(f'<rect x="{x0:.1f}" y="{y(lo):.1f}" width="{max(x1 - x0, 1):.1f}" height="{y(hi) - y(lo):.1f}" '
                     f'fill="{TARGET}" fill-opacity="0.3" stroke="{TARGET}" stroke-width="2" stroke-dasharray="5 3"/>')
        if x1 - x0 >= 26:
            o.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{min(y(x["pace"]), y(x["target"][0]) if x["target"] else 999) - 5:.1f}" '
                     f'text-anchor="middle" fill="{ink}" font-size="11">{sec_to_pace(x["pace"])}</text>')
    o.append(f'<line x1="{L}" y1="{B}" x2="{R}" y2="{B}" stroke="{muted}"/>')
    km_step = 1 if total <= 10 else 2 if total <= 22 else 5
    for kk in range(0, int(total) + 1, km_step):
        o.append(f'<text x="{sx(kk):.1f}" y="266" text-anchor="middle" fill="{muted}">{kk}</text>')
    o.append(f'<text x="{(L + R) / 2:.0f}" y="282" text-anchor="middle" fill="{muted}">Distance (km)</text>')
    o.append(f'<text x="12" y="{(T + B) / 2:.0f}" text-anchor="middle" fill="{muted}" '
             f'transform="rotate(-90 12 {(T + B) / 2:.0f})">Pace (min/km)</text>')
    leg = [("Warm-up/cool-down", COLORS["wucd"], 8), ("Paced", COLORS["paced"], 166), ("Recovery", COLORS["rest"], 224)]
    for name, col, lx in leg:
        o.append(f'<rect x="{lx}" y="298" width="10" height="10" rx="2" fill="{col}"/>'
                 f'<text x="{lx + 14}" y="307" fill="{ink}">{name}</text>')
    o.append(f'<rect x="300" y="298" width="10" height="10" fill="{TARGET}" fill-opacity="0.3" stroke="{TARGET}" '
             f'stroke-width="1.5" stroke-dasharray="3 2"/><text x="314" y="307" fill="{ink}">Target</text>')
    o.append("</svg>")
    return "\n".join(o)


def run(sessions: list[Session], icu, root: str, today: dt.date, days: int) -> list[str]:
    from .purpose import purpose
    oldest = today - dt.timedelta(days=days)
    by_id = {s.external_id: s for s in sessions}
    ev_ext = {e["id"]: e.get("external_id") for e in icu.events(oldest, today + dt.timedelta(days=1))
              if e.get("external_id")}
    outdir = os.path.join(root, "data", "reviews")
    os.makedirs(outdir, exist_ok=True)
    written = []
    for a in icu.activities(oldest, today):
        if "Run" not in (a.get("type") or ""):
            continue
        sess = by_id.get(ev_ext.get(a.get("paired_event_id")))
        if sess is None:
            d = a["start_date_local"][:10]
            sess = next((s for s in sessions if str(s.date) == d and s.is_run), None)
        laps = icu.activity_intervals(a["id"])
        slug = re.sub(r"[^a-z0-9]+", "-", (a.get("name") or "run").lower()).strip("-")[:40]
        base = f"{a['start_date_local'][:10]}-{slug}"
        md = review_md(a, sess, laps, purpose(sess) if sess else "").replace("{svg}", f"{base}.svg")
        segs = segments(sess, laps)
        path = os.path.join(outdir, f"{base}.md")
        with open(path, "w") as f:
            f.write(md)
        if segs:
            with open(os.path.join(outdir, f"{base}.svg"), "w") as f:
                f.write(chart_svg(segs, f"{a['start_date_local'][:10]} {sess.name if sess else a.get('name', '')}"))
            with open(os.path.join(outdir, f"{base}.json"), "w") as f:
                json.dump(segs, f, indent=1)
        written.append(path)
    print(f"{len(written)} run review(s) written to data/reviews/")
    return written
