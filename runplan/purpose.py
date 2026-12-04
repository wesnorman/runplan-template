"""'Purpose of today's run' text. Sessions can override with `purpose:` in the plan YAML."""
from __future__ import annotations

from .model import Session

EASY = "Easy pace (5:15-5:45, slower on hills or in heat is fine) - conversational the whole way."


def _rep_zones(s: Session) -> set:
    return {st.zone for st in s.steps if st.label == "rep" and st.zone}


def purpose(s: Session) -> str:
    if s.purpose:
        return s.purpose.strip()
    k = s.kind
    if k == "easy" and any(st.label == "strides" for st in s.steps):
        return ("Purpose: easy aerobic running plus strides to keep your legs used to moving quickly and "
                "practise good form at speed, without adding fatigue. " + EASY +
                " Strides: smooth and relaxed-fast, building speed each one; full recovery between.")
    if k == "easy" and s.day == "sun":
        return ("Purpose: recovery from Saturday's long run - gentle blood flow to loosen up. Keep it genuinely "
                "easy, slower than feels necessary. Strength B (posterior chain + Nordics) after.")
    if k == "easy":
        extra = " Strength A after." if s.strength and s.strength.startswith("A") else ""
        return ("Purpose: aerobic volume and recovery between quality days. Most of your fitness gains come "
                "from easy running done consistently. " + EASY + extra)
    if k == "trail":
        return ("Purpose: endurance plus strength from the hills, on softer ground. Run by feel - no pace "
                "targets. Walking steep climbs is fine; stay light and controlled on descents.")
    if k == "long":
        fin = next((st for st in s.steps if st.label == "finish"), None)
        txt = ("Purpose: the week's endurance run - builds aerobic capacity, fuel use and durability for the "
               "10k through to the marathon. " + EASY)
        if fin:
            from .model import sec_to_pace
            txt += (f" Finish the last {fin.km:g} km at steady pace (~{sec_to_pace(fin.target) if fin.target else fin.pace[0]}/km) to practise "
                    "running controlled and quicker on tired legs.")
        return txt + " Take water if it's hot."
    if k == "hills":
        return ("Purpose: strength and power for running - hills load the legs hard while capping top speed, "
                "so they're kinder to the hamstring than flat sprinting. Tall posture, drive the arms, strong "
                "rather than sprinting. Jog back down easily.")
    if k == "combo":
        return ("Purpose: hold threshold pace on legs loaded by hills - builds strength-endurance and teaches "
                "you to run well when tired. Threshold blocks are a little slower than usual (~4:15/km) for that "
                "reason. Hills strong, not all-out.")
    z = _rep_zones(s)
    if k == "progressive" and len(z) > 1:
        return ("Purpose: pyramid - short fast reps at the ends for speed and economy, longer reps in the "
                "middle for aerobic power. Run each rep to its own target, not by feel, and keep the last "
                "400 as controlled as the first.")
    if z == {"T"} or z == {"S"}:
        return ("Purpose: threshold work - raises the pace you can hold before fatigue builds quickly, the key "
                "engine from 5k to marathon. 'Comfortably hard': you could say a few words. Even reps; don't "
                "race them - finishing feeling you could do one more is right.")
    if z == {"RP"}:
        return ("Purpose: 5k race-pace rehearsal - groove the rhythm of ~3:50/km so race day feels familiar. "
                "Smooth and relaxed at pace; full jog recoveries.")
    if z == {"R"}:
        return ("Purpose: speed and running economy - teaches efficient form faster than race pace. Relaxed "
                "shoulders and hands, quick feet, full recoveries. Any hamstring awareness: stop the session.")
    if z == {"I"} or z == {"I", "RP"}:
        return ("Purpose: VO2max intervals - lift your aerobic ceiling, the main driver of 5k fitness. Hard but "
                "controlled: the last rep should match the first. If you can't hold pace, extend the recovery "
                "rather than dropping the pace.")
    if k == "race":
        return "Race / test day. Warm up well, start controlled, and race the second half."
    return ""
