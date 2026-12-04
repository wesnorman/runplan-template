# runplan

Your training plan in a text file -> checked against injury-risk rules -> structured workouts in
intervals.icu -> on your Garmin watch. Plus daily run reviews (lap by lap vs target) and Runna-style
pace suggestions you accept or reject.

## Setup (about 30 minutes)

### 1. intervals.icu (free)
1. Create an account at intervals.icu.
2. **Settings -> Connections -> Garmin Connect**: connect, and tick **Upload planned workouts**.
3. **Import your history**: in Garmin Connect (web) -> Account Settings -> Data Management -> Export Your Data.
   When Garmin emails the link, paste it into intervals.icu **Settings -> Import All Garmin Data**.
   (Garmin connection alone only brings in ~3 months.)
4. **Settings -> Run**: set your **threshold pace** (Garmin's lactate-threshold estimate is fine) and HR zones.
   Without a threshold pace, workouts reach the watch with no pace targets.
5. **Settings -> Developer Settings**: click **Generate** for an API key. Copy the key and your athlete ID (starts with "i").

### 2. GitHub (free)
1. On this page click **Use this template -> Create a new repository**. Make it **Private**.
2. In your new repo: **Settings -> Secrets and variables -> Actions -> New repository secret**:
   - `ICU_API_KEY` = your intervals.icu API key
   - `ICU_ATHLETE_ID` = your athlete ID (e.g. i123456)
3. **Settings -> Actions -> General -> Workflow permissions**: choose **Read and write permissions**, Save.

### 3. Your plan (with Claude)
The plan in `plan/block1.yaml` is only an example. Easiest route: a Claude Pro chat.
1. Connect GitHub to Claude (claude.ai -> Settings -> Connectors -> GitHub, and install the Claude GitHub App
   on your repo when asked).
2. Start a chat and say something like:
   > "Use my GitHub repo <you>/runplan. Read README.md and docs/PHILOSOPHY.md. Interview me about my running
   > (races, goals, history, injuries, schedule), fill in docs/CONTEXT.md, then write my plan into
   > plan/block1.yaml and my paces into plan/athlete.yaml. Run the checks, then sync one week as a test."
3. Check the first workout on your watch (pace targets should show as a range, not "No target"), then sync the rest.

### 4. Test sync (without Claude)
Actions tab -> **sync** -> Run workflow -> tick **apply**, weeks = `1`. Check intervals.icu and your watch.
Then run it again with weeks blank to load everything.

## Day to day
- **Move a session**: change its date in intervals.icu. The sync keeps your move.
- **Skip a session**: delete it in intervals.icu. The sync won't put it back.
- **Your own notes** (route, start time): write them under **YOUR NOTES:** in the workout. Don't start a line with "-".
- **Feedback**: set Feel and RPE on each activity in intervals.icu.
- **Daily job** (~4:30 am, Brisbane time - change `TZ` in `.github/workflows/*.yml`): pulls your runs, writes
  lap-by-lap reviews with charts to `data/reviews/`, checks the rules, makes pace suggestions, keeps the calendar in sync.
- **Changing the plan**: edit `plan/*.yaml` (or ask Claude). Pushing a change syncs it automatically.
- intervals.icu only sends about 7 days ahead to Garmin; later weeks arrive day by day.

## Plan file cheatsheet (`plan/block1.yaml`)
```
easy / long / trail : {kind: easy, km: 8}  (+ strides: 6, finish: {km: 3, pace: S}, strength: A|B)
intervals           : {kind: intervals, wu: 2, reps: 4, rep_km: 1.5, pace: T, rest_s: 90, cd: 2}  (rest: walk)
progressive/pyramid : {kind: progressive, wu: 2, rep_km: [0.4, 0.8, 1.2], pace: [R, I, I], rest_s: 120, cd: 2}
hills               : {kind: hills, wu: 3, reps: 8, rep_s: 30, rest_s: 60, cd: 3}
threshold + hills   : {kind: combo, wu: 2, blocks: 3, t_km: 1.5, t_pace: "T+4", hill_reps: 4, rep_s: 45, cd: 2}
race                : {kind: race, wu: 3, race_km: 5, cd: 2, pace: RP}
pace values         : a zone (E S T I RP R), a zone with offset ("T+4" = 4 s/km slower), or "4:10-4:15"
optional per session: name, purpose: "...", fixed: true (no pace tracking/adjusting)
```

## Commands (local, optional)
```
pip install -r requirements.txt
python -m runplan preview --week 1
python -m runplan check
python -m runplan sync            # dry run (needs ICU_API_KEY, ICU_ATHLETE_ID env vars)
python -m runplan sync --apply
```
