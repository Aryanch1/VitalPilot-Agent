# VitalPilot Agent

A Jarvis like health habits helper assistant built by Aryanmouli Cherupalli.
You speak in plain words. VitalPilot plans the step, uses its tools,
verifies the result against what it stored, and reports back plainly.

VitalPilot is a tracking tool only. It never diagnoses anything and
never gives medical advice. For medical concerns, see a clinician.

## What it does

- Habits in plain words with daily, weekdays, or N times a week
  targets. Duplicate habits are refused, and a second check in on the
  same day is noted, never double counted.
- Streaks and habit progress this week against each target.
- Water logging in glasses or ml (250 ml counts as one glass) against
  your remembered water goal, 8 glasses by default.
- Sleep logging with an honest average, and a plain "no data" answer
  when nothing is logged. Sleep over 24 hours is refused.
- Steps today and this week against your remembered step goal, 8,000
  by default.
- Workout logging with weekly session and minute totals.
- Mood and energy logging on a 1 to 10 scale, with validation and a
  trend average.
- A weekly health report built only from your actual logs: habit
  completion, water, sleep, steps, workouts, and mood, with honest
  gaps where nothing was logged.
- Plan my week: a deterministic spread of your habits across the days
  based only on the targets you set. No medical claims.
- Preference memory that persists between sessions and can be viewed
  and cleared: water goal, step goal, wake time, and anything else.
- An approval inbox for destructive actions (delete all habits, delete
  all logs, clear memory) with risk labels, a plain consequence line,
  approve, edit, reject, and snooze, and 48 hour expiry for stale
  requests.
- Reminders you can create, list, complete, and cancel in plain
  language, plus follow up tracking closed only when you resolve them.
- A daily health briefing: habits checked in today, what is still
  open, water against goal, reminders due, follow ups, approvals.
- Voice input and output where the platform allows, typed fallback
  everywhere else, said plainly.
- Gemini governs general questions when a key is present. With no
  key, or a key that does not work, VitalPilot says plainly that it is
  in offline demo mode and every local tool still works. In every
  mode it refuses to diagnose or give medical advice.

## Example session

Real output from a local run. The full 28 command trial is in
`examples/trial-session.txt`.

```text
you> add habit gym 3 times a week
[demo] plan: add habit gym
Habit saved: gym, 3 times a week (target 3 check ins a week). Say done gym when you do it.

you> done gym
[demo] plan: check in gym
Checked in: gym for today. That is 1 of 3 this week. Streak: 1 day(s).

you> log water 500 ml
[demo] plan: log water
Logged 2 glasses of water. (500 ml counts as 2 glasses at 250 ml a glass.) Today: 4 of 10 glasses goal.

you> weekly report
[demo] plan: weekly health report
Weekly health report, 2026-12-28 to 2027-01-03, from your actual logs only.
Habit morning stretch: 1 of 7 check ins this week.
Habit gym: 1 of 3 check ins this week.
Habits overall: 2 of 15 target check ins (13 percent).
Water: 4 glasses logged across 1 day(s) this week.
Sleep: average 7.5 hours across 1 logged night(s).
Steps: 6,500 logged this week.
Workouts: 1 session(s), 30 minutes total.
Mood: average 7 of 10, energy average 6 of 10, across 1 entry.
Tracking only, not medical advice. For medical concerns, see a clinician.
```

## Run it

### Windows desktop (exe)

Download `VitalPilot.exe` from the Releases page:
https://github.com/Aryanch1/VitalPilot-Agent/releases/tag/exe-v1.0.0
and double click it. No install needed. The exe is unsigned, so
Windows SmartScreen may ask you to confirm the first time. Choose
More info, then Run anyway.

For live Gemini answers, set your free Gemini key as an environment
variable before launching:

```powershell
$env:GEMINI_API_KEY="your-free-key-here"
.\VitalPilot.exe
```

Without a key the app runs in clearly labelled offline demo mode.

### Desktop from source (Python 3.12, standard library only)

```bash
python desktop/cli.py "briefing"
python desktop/cli.py            # interactive, type help
python desktop/app.py            # desktop window
```

State lives in `vitalpilot-state.json`, or set `VITALPILOT_STATE`.

### Mobile and web (Expo)

Download `VitalPilot.apk` from the Releases page:
https://github.com/Aryanch1/VitalPilot-Agent/releases/tag/apk-v1.0.0
or run from source:

```bash
npm install
npm run web        # web app
npm run android    # Android
```

On mobile you can paste your own free Gemini key in the app; it stays
on the device. On web, the `/api/ask` endpoint reads `GEMINI_API_KEY`
from the server environment. No key anywhere means offline demo mode.

## How it works

One agent loop everywhere: understand the request, plan the step, call
the tool, verify against stored state, report back. The Python engine
(`desktop/agent.py`) and the JavaScript engine (`lib/engine.js`)
mirror each other command for command. Destructive actions never run
directly; they wait in the approval inbox for a human yes. The Gemini
key lives only in an environment variable or on your own device, never
in code. Reports are built only from logs you actually entered, and
the week planner only spreads the targets you set.

## Tests

```bash
python -m pytest tests/test_agent.py -q   # 33 passed
npm test                                  # 17 passed
npm run typecheck && npm run lint         # clean
```

## Tech

Python standard library (desktop, CLI, Tkinter window, PyInstaller
exe), Expo and React Native (Android APK and web), Gemini for general
questions with offline demo fallback, GitHub Actions for the exe and
APK release builds.

## License

MIT License. Copyright (c) 2026 Aryanmouli Cherupalli.
