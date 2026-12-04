import datetime as dt

from runplan import render, rules
from runplan.cli import load_all, to_events, with_user_notes, NOTES_SEP
from runplan.model import build_session

CFG, SESSIONS = load_all()


def test_plan_loads_and_rules_only_warn():
    assert SESSIONS
    assert all(f.level == "warn" for f in rules.check(SESSIONS, [], CFG))


def test_spike_rule_catches_jump():
    s = build_session(1, dt.date(2027, 1, 4), "sat", {"kind": "long", "km": 14}, CFG)
    assert any(x.rule.startswith("R1") for x in rules.check([s], [], CFG))  # 14 > 12 * 1.1


def test_target_and_watch_window():
    s = build_session(1, dt.date(2027, 1, 4), "tue",
                      {"kind": "intervals", "wu": 2, "reps": 4, "rep_km": 1.5, "pace": "T", "rest_s": 90, "cd": 2}, CFG)
    txt = render.workout_text(s)
    assert "- 1.5km 4:07-4:17/km Pace" in txt and "Main Set 4x" in txt
    assert "@ 4:12" in render.event_name(s)


def test_events_have_stable_ids():
    ids = [e["external_id"] for s in SESSIONS for e in to_events(s)]
    assert len(ids) == len(set(ids))


def test_user_notes_survive_sync():
    gen = "Warmup\n- Easy 3km\n\nPurpose: test"
    edited = with_user_notes(gen, "") + "Route: river loop\n"
    assert with_user_notes(gen + " v2", edited).endswith("Route: river loop\n")
    assert NOTES_SEP in edited


def test_auto_laps_merge_into_steps():
    from runplan import review
    s = build_session(1, dt.date(2027, 1, 4), "tue",
                      {"kind": "intervals", "wu": 2, "reps": 2, "rep_km": 2, "pace": "T", "rest_s": 120, "cd": 2}, CFG)
    L = [(1000, 337), (1000, 315), (1000, 255), (1000, 257), (370, 120), (1000, 252), (1000, 253),
         (370, 120), (1000, 309), (1000, 331)]
    laps = [{"distance": d, "moving_time": t, "average_speed": d / t} for d, t in L]
    assert [st.label for _, st in review.align(s, laps)] == ["warmup", "rep", "jog", "rep", "jog", "cooldown"]


def test_suggestion_needs_three_sessions():
    from runplan import adapt
    mk = lambda d, dev: [{"zone": "T", "dev": dev, "date": d, "session": d, "rpe": 6, "temp": 25}]
    today = dt.date(2027, 3, 1)
    assert adapt.suggest(mk("2027-02-01", -4) + mk("2027-02-08", -5), {}, CFG, today) == []
    assert adapt.suggest(mk("2027-02-01", -4) + mk("2027-02-08", -5) + mk("2027-02-15", -4), {}, CFG, today)
