# runplan – your running plan, on your Garmin, built around you

**What it does**
- Your training plan lives in two text files.
- Every workout is sent to **intervals.icu** (a free training website), which puts it on your **Garmin** watch.
- Every morning it reviews your runs lap by lap against the targets, checks the plan against injury-risk rules,
  and suggests pace changes when you're consistently faster or slower than planned.
- Claude helps you build the plan and adjust it.

You don't need to know anything about coding. You'll use three websites: **intervals.icu**, **GitHub** and **Claude**.

**Do the setup on a computer** (not a phone). Allow about 45 minutes.

---

## Claude Standard (free) vs Claude Pro – which do I need?

Everything in the app runs for free. The only difference is how you work with Claude.

| | Claude Standard (free) | Claude Pro (paid) |
|---|---|---|
| Workouts on your watch, daily reviews, rule checks, pace suggestions | ✅ | ✅ |
| Building your plan | Claude writes it in chat; **you copy and paste** it into GitHub (2–3 files) | Claude writes it **straight into your files** and syncs it |
| Changing the plan later | Ask Claude for the changed lines, paste them in | Just ask ("move Thursday's run to Friday") |
| Feedback on a run | Copy your run review from GitHub into the chat | "Feedback on this morning's run" – Claude reads it itself |
| Effort | A few minutes of copy-paste each time | Nothing extra |

Start with Standard. If the copy-pasting gets tedious, upgrade and follow the Pro steps in Part B.

---

## Part A – One-off setup

### A1. Create your intervals.icu account and connect Garmin
1. Go to **intervals.icu** and sign up (free).
2. Click your **profile icon** (top right) → **Settings**.
3. Find **Garmin Connect** under **Connections** → click **Connect** → log in to Garmin and allow access.
4. Back in intervals.icu, in the Garmin box, tick **Upload planned workouts** (this is what puts workouts on your watch).

### A2. Bring in your running history
Connecting Garmin only brings in about the last 3 months. For everything:
1. In a browser, go to **connect.garmin.com** → profile icon → **Account Settings** → **Data Management** →
   **Export Your Data** → **Request Data Export**.
2. Garmin emails you a download link (can take a day or two). **Don't download it.** Copy the link.
3. In intervals.icu → **Settings** → **Import All Garmin Data** → paste the link → go.

### A3. Set your threshold pace and heart-rate zones in intervals.icu
1. Find your **lactate threshold pace**: Garmin Connect app → **Performance Stats** → **Lactate Threshold**
   (or use a recent race – ask Claude to estimate it).
2. intervals.icu → **Settings** → **Run** → set **Threshold pace** (e.g. 4:30/km).
   **Important:** without this, workouts arrive on your watch with no pace targets.
3. While you're there, check your **heart-rate zones** (max HR, resting HR, threshold HR).

### A4. Get your intervals.icu API key
This lets the app send workouts to your intervals.icu calendar.
1. intervals.icu → **Settings** → scroll to **Developer Settings**.
2. Next to **API key**, click **Generate**. Copy the key into a note for a minute – treat it like a password.
3. Also copy your **Athlete ID** (starts with **i**, e.g. `i123456`).

### A5. Create a GitHub account
1. Go to **github.com** → **Sign up** (free). Verify your email.

### A6. Make your own copy of this app
1. Make sure you're logged in to GitHub, then come back to this page.
2. Click the green **Use this template** button (top right) → **Create a new repository**.
3. **Repository name:** `runplan`. Choose **Private**. Click **Create repository**.

You now have your own copy at `github.com/YOUR-USERNAME/runplan`. Do everything below in **your copy**.

### A7. Give your copy your intervals.icu key
1. In your copy, click **Settings** (top menu of the repo, not your account settings).
2. Left menu → **Secrets and variables** → **Actions**.
3. Click **New repository secret**:
   - **Name:** `ICU_API_KEY`  **Secret:** your API key → **Add secret**
4. Click **New repository secret** again:
   - **Name:** `ICU_ATHLETE_ID`  **Secret:** your athlete ID (e.g. `i123456`) → **Add secret**

### A8. Let the app save its daily reviews
1. Still in **Settings** → left menu → **Actions** → **General**.
2. Scroll to **Workflow permissions** → choose **Read and write permissions** → **Save**.

### A9. (Only if you're not in Brisbane) Set your time zone
The daily job runs at about 4:30 am Brisbane time. If you live elsewhere, ask Claude to change the time zone for you
(Pro), or tell Claude your city and it'll tell you what to edit (Standard).

✅ Setup done. Next: your plan.

---

## Part B – Build your plan

Your plan is made of three files in your copy:
- `docs/CONTEXT.md` – about you: race results, goals, injuries, schedule, preferences.
- `plan/athlete.yaml` – your pace zones and settings.
- `plan/block1.yaml` – the actual workouts, week by week.

The training approach (mostly easy running, two quality sessions + a long run per week, injury-risk rules) is
explained in `docs/PHILOSOPHY.md`. Claude follows it when building your plan.

### Option 1 – Claude Standard (free)

**B1. Have Claude interview you and write the files**
1. Open **claude.ai** and start a new chat.
2. Copy and paste this (fill in your own details at the end, or let Claude ask):

> I'm setting up a running plan app. The instructions and file formats are in this public GitHub repo:
> https://github.com/wesnorman/runplan-template – please read README.md (especially "Appendix – plan file
> format"), docs/PHILOSOPHY.md, plan/athlete.yaml and plan/block1.yaml.
> Then interview me about my running: recent race results, goals and race dates, weekly km and runs per week,
> injury history, which days I can run, long-run day, strength training, and whether I prefer pace or HR targets.
> When you have enough, give me the complete contents of three files, each in its own code block, ready to paste:
> docs/CONTEXT.md, plan/athlete.yaml and plan/block1.yaml. Follow the formats exactly.

   If Claude says it can't open the link, open each of those files on GitHub, copy the text, and paste it into the chat.

**B2. Paste the files into your copy on GitHub** (do this for each of the three files)
1. In your copy on GitHub, click into the folder (e.g. `plan`) → click the file (e.g. `block1.yaml`).
2. Click the **pencil icon** (Edit) at the top right of the file.
3. Click inside the text, press **Ctrl+A** (select all), then **Ctrl+V** to paste Claude's version.
4. Click the green **Commit changes...** → **Commit changes**.

**B3. Check it worked**
1. Click the **Actions** tab at the top of your copy.
2. After saving a plan file, a run called **sync** starts automatically. Wait a minute.
   - **Green tick ✅** – your workouts are now in intervals.icu. Go to Part C.
   - **Red cross ❌** – click it → click the red step → copy the error text → paste it into your Claude chat and
     ask it to fix the file. Paste the fixed version in again (B2).

### Option 2 – Claude Pro

**B1. Connect Claude to your GitHub copy** (once)
1. Upgrade at claude.ai → **Settings** → **Billing**.
2. claude.ai → **Settings** → **Connectors** → **GitHub** → **Connect**, and approve on GitHub.
3. On GitHub, go to **github.com/settings/installations** → next to **Claude** click **Configure** →
   under **Repository access** pick **Only select repositories** → choose your `runplan` → **Save**.

**B2. Ask Claude to build it**
Start a new chat on claude.ai and paste:

> Use my GitHub repo YOUR-USERNAME/runplan. Read README.md and docs/PHILOSOPHY.md. Interview me about my running
> (races and goals, recent results, weekly km, injury history, schedule, preferences), fill in docs/CONTEXT.md,
> then write my paces into plan/athlete.yaml and my plan into plan/block1.yaml. Run the checks and push the changes
> (pushing syncs them to intervals.icu), then check the sync worked.

Claude asks you questions, writes the files, checks them and syncs. You may need to tap **Approve** when it asks for
access to your repo.

---

## Part C – Check a workout reaches your watch

Saving your plan (Part B) already sent all the workouts to intervals.icu – that's what the green tick means.
1. Open **intervals.icu** → **Calendar**. Your workouts should be there, plus a summary note each Monday.
2. Within an hour or so the next few days appear in **Garmin Connect** (calendar). Open the **Garmin Connect app**
   with your watch nearby so it syncs.
3. On the watch: **Training** → **Workouts** (or start a run – the watch offers today's workout).
   Open an interval workout and check the reps show a **pace range** (e.g. 4:25–4:35). If it says **No target**,
   your threshold pace isn't set in intervals.icu (A3).
4. Garmin only receives about **7 days ahead**; later workouts arrive day by day.

---

## Part D – Day to day

**Running a workout**
- Start a run on your watch → choose **Do workout** when today's workout pops up (or Training → Workouts).
- Hill sessions have a **Run to hill** step: press the **lap** button when you reach the bottom of the hill.

**Moving or skipping a session**
- Open the workout in **intervals.icu** and change its date. The app keeps your change.
- To skip a session, delete it in intervals.icu. The app won't put it back.
- If a move breaks one of the rules (e.g. two hard days in a row), a note appears next morning:
  "Rule flag … (your call)". Nothing is blocked – it's just a heads-up.

**Your own notes** (route, start time)
- In the workout's description in intervals.icu, write under the line **YOUR NOTES:**. They're kept when the plan updates.
- Don't start a note line with a dash (-) – intervals.icu treats those lines as workout steps.

**After each run**
- In intervals.icu, open the activity and set **Feel** and **RPE** (effort 1–10). This feeds the pace suggestions.

**Feedback on a run**
- Every morning the app writes a review of each run: a lap-by-lap table and a pace chart, in your copy under
  `data/reviews/` (one file per run).
- **Standard:** open the day's `.md` file on GitHub, copy the text, paste it into a Claude chat and ask for feedback.
- **Pro:** just ask "Feedback on this morning's run?" – Claude reads it (and can run the review straight away).

**Pace suggestions**
- If three sessions in a row in the same pace zone are clearly faster (or slower) than target, a note appears in your
  intervals.icu calendar, e.g. "Pace suggestion: threshold 4:30 -> 4:26".
- To accept: edit the note's title so it starts with **ACCEPT**. To reject: start it with **REJECT**, or delete it.
  Next morning, accepted changes are applied to all future workouts in that zone.

**Changing the plan / next training block**
- **Standard:** tell Claude what you want changed and paste in your current `plan/block1.yaml` (copy it from GitHub).
  Ask for the full updated file, then paste it back in (Part B2). It syncs automatically.
- **Pro:** just ask Claude ("move Saturday's long run to Sunday", "build my next block for the half marathon").

**Weekly overview**
- Each Monday in your intervals.icu calendar there's a note with the week's planned km, runs and long run.

---

## Part E – If something goes wrong

| Problem | Fix |
|---|---|
| Email from GitHub: "Run failed" | Actions tab → click the failed run → the red step → copy the error into Claude and ask what to fix. |
| Watch shows **No target** on reps | Set **Threshold pace** in intervals.icu → Settings → Run (A3). |
| Workouts not on the watch | Only ~7 days are sent. Check **Upload planned workouts** is ticked (A1). Open the Garmin Connect app to sync the watch. |
| Workouts not in intervals.icu | Check the two secrets (A7) – names must be exactly `ICU_API_KEY` and `ICU_ATHLETE_ID`. |
| Daily reviews not appearing | Check Workflow permissions (A8). |

---

## Appendix – plan file format (for Claude)

`plan/block1.yaml` – one entry per week; days are `mon`…`sun`:

```
easy / long / trail : {kind: easy, km: 8}   (+ strides: 6, finish: {km: 3, pace: S}, strength: A|B)
intervals           : {kind: intervals, wu: 2, reps: 4, rep_km: 1.5, pace: T, rest_s: 90, cd: 2}   (rest: walk)
progressive/pyramid : {kind: progressive, wu: 2, rep_km: [0.4, 0.8, 1.2], pace: [R, I, I], rest_s: 120, cd: 2}
hills               : {kind: hills, wu: 3, reps: 8, rep_s: 30, rest_s: 60, cd: 3}
threshold + hills   : {kind: combo, wu: 2, blocks: 3, t_km: 1.5, t_pace: "T+4", hill_reps: 4, rep_s: 45, cd: 2}
race                : {kind: race, wu: 3, race_km: 5, cd: 2, pace: RP}
pace values         : a zone (E S T I RP R), a zone with offset ("T+4" = 4 s/km slower), or "4:10-4:15"
per session (opt.)  : name, purpose: "...", fixed: true (no pace tracking/adjusting)
per week (opt.)     : note: "...", nordics: "2 x 3", return_phase: true (max 2 hard sessions)
```

`plan/athlete.yaml` – pace zones (E easy, S steady, T threshold, I VO2/5k, RP race pace, R fast reps),
heart-rate zone 2, the starting longest run for the 10% rule, and settings. Each rep gets one target pace (middle of
its zone); the watch alerts if you're more than 5 s/km either side.

**Commands** (for Claude Pro / advanced): `python -m runplan preview --week 1`, `python -m runplan check`,
`python -m runplan sync --apply`.
