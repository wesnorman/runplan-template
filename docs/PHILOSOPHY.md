# Training philosophy

## Principles
1. **Mostly easy.** ~80% of running easy (conversational; heart rate in zone 2). Two quality sessions + one long run per week. A race counts as a quality session.
2. **Periodised.** Each block goes general -> specific -> taper, keeping a small dose of the previous block's speed.
3. **Paces from performance.** Zones are set from recent races or your Garmin lactate-threshold pace, and reset after every race or test.
4. **Strength is part of the plan:** A (mid-week: heavy squats/split squats/calves/hips, moderate hinges) and B (weekend: posterior chain + Nordics).

## Guardrails (`python -m runplan check`) - all are warnings, never blocks
| Rule | Detail | Basis |
|---|---|---|
| R1 single-run spike | No run > 110% of the longest run in the previous 30 days | Frandsen et al. 2025, BJSM 59(17):1203-1210 (Garmin-RUNSAFE, ~5,200 runners) |
| R2 hard-session cap | Return-from-injury weeks <= 2; otherwise <= 3 (2 quality + long run/race) | Intensity distribution research |
| R3 spacing | No hard sessions on consecutive days | Hard/easy principle |
| R4 strength | No hard session the day after strength B | Fatigued hamstrings before speed work |
| R5 weekly (soft) | Week > 125% of the biggest of the previous 3 weeks | Sanity check |
| R7 whole km | Easy/long runs in whole km | Preference (rules.whole_km) |

Rule breaks show up as "Rule flag ... (your call)" notes in the intervals.icu calendar.

## Workout format
- Efforts by distance with a single target pace; the watch alerts outside target +/- 5 s/km. Recoveries by time (written in seconds).
- Hill reps by time; recovery = walk 30 s + jog down for the rep's length. A press-lap step starts the reps at the base of the hill.
- Total km, turnaround and the flat stretch are in each workout's name.

## Adapting paces (`runplan adapt`, daily)
- Each paced lap is compared with its target window. Three sessions in a row clearly off (>= 3 s/km) in the same zone -> a suggestion note in the calendar.
- Rename the note to ACCEPT or REJECT (deleting = reject). Accepted shifts apply to future sessions only. Max 5 s/km per suggestion; no "faster" suggestion if RPE averaged >= 8.
