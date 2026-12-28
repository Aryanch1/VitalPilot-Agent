"""VitalPilot Agent engine. Author: Aryanmouli Cherupalli. MIT License.

A Jarvis like health habits helper assistant. Plain language commands
in, a clear plan, real tools, and a verified report back. Habits with
daily, weekday, or N times a week targets, check ins with streaks and
weekly progress, water, sleep, steps, workout, and mood logs, a weekly
report built only from actual logs, a deterministic week planner,
preference memory you can view and clear, an approval inbox for
destructive actions, reminders, follow up tracking, and a daily
briefing. Gemini governs general questions when a key is present in
the environment; with no key the agent says plainly that it is in
offline demo mode and every local tool still works.

VitalPilot is a tracking tool only. It never diagnoses anything and
never gives medical advice. For medical concerns, see a clinician.
"""

import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone

GEMINI_MODEL = "gemini-2.0-flash"
APPROVAL_EXPIRY_HOURS = 48
DISCLAIMER = ("Tracking only, not medical advice. "
              "For medical concerns, see a clinician.")
DEFAULT_WATER_GOAL = 8
DEFAULT_STEP_GOAL = 8000
ML_PER_GLASS = 250
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
             "Saturday", "Sunday"]
WEEK_SPREAD = {
    1: [0], 2: [0, 3], 3: [0, 2, 4], 4: [0, 1, 3, 5],
    5: [0, 1, 2, 3, 4], 6: [0, 1, 2, 3, 4, 5], 7: [0, 1, 2, 3, 4, 5, 6],
}

HELP_TEXT = """VitalPilot commands, in plain words:
Habits: add habit morning stretch daily | add habit gym 3 times a week | add habit vitamins weekdays | habits | done morning stretch | check in gym | streak gym | habit progress | delete habit gym
Water: log water 2 glasses | log water 500 ml | water today | remember my water goal is 10
Sleep: log sleep 7.5 hours | sleep average
Steps: log steps 6500 | steps today | steps this week | remember my step goal is 10000
Workouts: log workout run 30 minutes | workouts this week
Mood: log mood 7 energy 6 | mood trend
Reports: weekly report | health report | plan my week | briefing
Memory: remember wake time is 6 am | what do you remember | forget everything
Approvals: approvals | approve 1 | reject 1 | snooze approval 1 | edit approval 1 note here | delete all habits | delete all logs
Reminders: remind me tomorrow to stretch | reminders | done reminder 1 | cancel reminder 1
Follow ups: follow up on new running shoes | follow ups | resolve follow up 1
Also: voice | help
Tracking only, not medical advice. For medical concerns, see a clinician."""


def blank_state():
    return {
        "preferences": {},
        "habits": [],
        "checkIns": [],
        "water": [],
        "sleep": [],
        "steps": [],
        "workouts": [],
        "mood": [],
        "approvals": [],
        "reminders": [],
        "followUps": [],
        "counters": {"habit": 0, "checkIn": 0, "log": 0, "approval": 0,
                     "reminder": 0, "followUp": 0},
    }


def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        state = blank_state()
        state.update(data)
        return state
    except (OSError, ValueError):
        return blank_state()


def save_state(path, state):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)


def _now(now):
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, str):
        return datetime.fromisoformat(now.replace("Z", "+00:00"))
    return now


def _parse_day(text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _week_bounds(today):
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=6)


def _fmt(value):
    if float(value) == int(value):
        return str(int(value))
    return f"{float(value):.2f}".rstrip("0").rstrip(".")


def _goal(state, needle, default):
    for key, value in state["preferences"].items():
        if needle in key:
            match = re.search(r"[\d,]+", str(value))
            if match:
                return int(match.group(0).replace(",", ""))
    return default


def _find_habit(state, name):
    name = name.strip().lower()
    for habit in state["habits"]:
        if habit["name"].lower() == name:
            return habit
    for habit in state["habits"]:
        if name in habit["name"].lower():
            return habit
    return None


def _target(habit):
    if habit["frequency"] == "daily":
        return 7
    if habit["frequency"] == "weekdays":
        return 5
    return habit["targetPerWeek"]


def _frequency_label(habit):
    if habit["frequency"] == "daily":
        return "daily"
    if habit["frequency"] == "weekdays":
        return "weekdays"
    return f"{habit['targetPerWeek']} times a week"


def _checkins_between(state, habit_id, start, end):
    return [c for c in state["checkIns"] if c["habitId"] == habit_id
            and start.isoformat() <= c["date"] <= end.isoformat()]


def _streak(state, habit, today):
    days = {_parse_day(c["date"]) for c in state["checkIns"]
            if c["habitId"] == habit["id"]}
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _logs_between(entries, start, end):
    return [e for e in entries
            if start.isoformat() <= e["date"] <= end.isoformat()]


def _expire_approvals(state, now):
    for approval in state["approvals"]:
        if approval["status"] != "pending":
            continue
        created = datetime.fromisoformat(approval["createdAt"])
        if now - created > timedelta(hours=APPROVAL_EXPIRY_HOURS):
            approval["status"] = "expired"


def _add_approval(state, kind, title, risk, consequence, now):
    state["counters"]["approval"] += 1
    approval = {
        "id": state["counters"]["approval"], "kind": kind, "title": title,
        "risk": risk, "consequence": consequence, "status": "pending",
        "createdAt": now.isoformat(), "snoozedUntil": None, "note": "",
    }
    state["approvals"].append(approval)
    return approval


def _approval_reply(approval):
    return (f"Approval needed (#{approval['id']}, risk: {approval['risk']}): "
            f"{approval['title']}. {approval['consequence']} "
            f"Say approve {approval['id']}, reject {approval['id']}, or "
            f"snooze approval {approval['id']}. It expires in "
            f"{APPROVAL_EXPIRY_HOURS} hours if you do nothing.")


def weekly_report(state, today):
    monday, sunday = _week_bounds(today)
    lines = [f"Weekly health report, {monday.isoformat()} to "
             f"{sunday.isoformat()}, from your actual logs only."]
    if state["habits"]:
        done_total = 0
        target_total = 0
        for habit in state["habits"]:
            done = len(_checkins_between(state, habit["id"], monday, sunday))
            target = _target(habit)
            done_total += min(done, target)
            target_total += target
            lines.append(f"Habit {habit['name']}: {done} of {target} "
                         f"check ins this week.")
        pct = round(100 * done_total / target_total) if target_total else 0
        lines.append(f"Habits overall: {done_total} of {target_total} "
                     f"target check ins ({pct} percent).")
    else:
        lines.append("No habits saved yet, so there is no habit progress "
                     "to report.")
    water = _logs_between(state["water"], monday, sunday)
    if water:
        total = sum(e["glasses"] for e in water)
        days = len({e["date"] for e in water})
        lines.append(f"Water: {_fmt(total)} glasses logged across "
                     f"{days} day(s) this week.")
    else:
        lines.append("No water logged this week.")
    sleep = _logs_between(state["sleep"], monday, sunday)
    if sleep:
        avg = sum(e["hours"] for e in sleep) / len(sleep)
        lines.append(f"Sleep: average {_fmt(round(avg, 2))} hours across "
                     f"{len(sleep)} logged night(s).")
    else:
        lines.append("No sleep logged this week.")
    steps = _logs_between(state["steps"], monday, sunday)
    if steps:
        lines.append(f"Steps: {sum(e['steps'] for e in steps):,} logged "
                     f"this week.")
    else:
        lines.append("No steps logged this week.")
    workouts = _logs_between(state["workouts"], monday, sunday)
    if workouts:
        lines.append(f"Workouts: {len(workouts)} session(s), "
                     f"{sum(e['minutes'] for e in workouts)} minutes total.")
    else:
        lines.append("No workouts logged this week.")
    mood = _logs_between(state["mood"], monday, sunday)
    if mood:
        mood_avg = sum(e["mood"] for e in mood) / len(mood)
        energy_avg = sum(e["energy"] for e in mood) / len(mood)
        lines.append(f"Mood: average {_fmt(round(mood_avg, 2))} of 10, "
                     f"energy average {_fmt(round(energy_avg, 2))} of 10, "
                     f"across {len(mood)} entr"
                     f"{'y' if len(mood) == 1 else 'ies'}.")
    else:
        lines.append("No mood logged this week.")
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def briefing(state, now):
    today = now.date()
    lines = [f"Health briefing for {today.isoformat()}."]
    if state["habits"]:
        done_ids = {c["habitId"] for c in state["checkIns"]
                    if c["date"] == today.isoformat()}
        lines.append(f"Habits checked in today: {len(done_ids)} of "
                     f"{len(state['habits'])}.")
        waiting = [h["name"] for h in state["habits"]
                   if h["id"] not in done_ids]
        if waiting:
            lines.append("Still open today: " + ", ".join(waiting) + ".")
    else:
        lines.append("No habits saved yet. Say: add habit morning stretch "
                     "daily.")
    water_goal = _goal(state, "water goal", DEFAULT_WATER_GOAL)
    water_today = sum(e["glasses"] for e in state["water"]
                      if e["date"] == today.isoformat())
    lines.append(f"Water today: {_fmt(water_today)} of {water_goal} "
                 "glasses goal.")
    due = [r for r in state["reminders"] if not r["done"]
           and _parse_day(r["due"]) <= today]
    if due:
        lines.append("Reminders due: " + "; ".join(r["title"] for r in due)
                     + ".")
    open_follow = [f for f in state["followUps"] if not f["done"]]
    if open_follow:
        lines.append("Open follow ups: " +
                     "; ".join(f["title"] for f in open_follow) + ".")
    pending = [a for a in state["approvals"] if a["status"] == "pending"]
    if pending:
        lines.append(f"{len(pending)} approval(s) waiting. Say approvals.")
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def gemini_answer(command, preferences):
    """Live Gemini answer, or None. Key from environment only."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    prompt = (
        "You are VitalPilot, a health habits tracking assistant built by "
        "Aryanmouli Cherupalli. Answer plainly and briefly. You are a "
        "tracking helper only: never diagnose any condition, never give "
        "medical advice, never recommend treatment or medication, and "
        "tell the user to see a clinician for any medical concern. "
        "Never invent facts; say clearly when you are unsure. "
        "Preferences: " + json.dumps(preferences) + "\nUser: " + command)
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent",
        data=body, headers={"Content-Type": "application/json",
                            "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.load(response)
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None


def handle(state, command, now=None, gemini_text=None):
    now = _now(now)
    today = now.date()
    _expire_approvals(state, now)
    text = " ".join(str(command).strip().split())
    low = text.lower()

    def result(tool, plan, reply, verified=True, mode="demo"):
        return {"state": state, "tool": tool, "plan": plan, "reply": reply,
                "verified": verified, "mode": mode}

    if not text or low in ("help", "commands"):
        return result("help", "show commands", HELP_TEXT)

    if low == "voice":
        return result("voice", "voice fallback",
                      "Voice input is not available in this desktop route, "
                      "so typed input stays on. The web app offers voice "
                      "buttons where the browser speech tools exist.")

    match = re.match(r"remember (.+?) is (.+)$", text, re.I)
    if match:
        key = match.group(1).strip().lower()
        state["preferences"][key] = match.group(2).strip()
        verified = state["preferences"].get(key) == match.group(2).strip()
        return result("memory", f"remember {key}",
                      f"Remembered: {key} is {state['preferences'][key]}.",
                      verified)
    if low in ("what do you remember", "memory", "preferences"):
        if not state["preferences"]:
            return result("memory", "show memory",
                          "Nothing remembered yet. Say: remember my water "
                          "goal is 10.")
        lines = [f"{k}: {v}" for k, v in sorted(state["preferences"].items())]
        return result("memory", "show memory",
                      "What I remember:\n" + "\n".join(lines))
    if low in ("forget everything", "clear memory"):
        approval = _add_approval(
            state, "clear-memory", "Clear all remembered preferences",
            "medium", "Every remembered preference is deleted. Habits and "
            "logs stay.", now)
        return result("approval", "request approval to clear memory",
                      _approval_reply(approval))

    if low == "delete all habits":
        if not state["habits"]:
            return result("approval", "check habits",
                          "There are no habits to delete.")
        approval = _add_approval(
            state, "delete-habits",
            f"Delete all {len(state['habits'])} habit(s)", "high",
            "Every habit and its check ins are deleted. Water, sleep, "
            "steps, workout, and mood logs stay. This cannot be undone.",
            now)
        return result("approval", "request approval to delete habits",
                      _approval_reply(approval))
    if low == "delete all logs":
        total = sum(len(state[k]) for k in
                    ("water", "sleep", "steps", "workouts", "mood"))
        if not total:
            return result("approval", "check logs",
                          "There are no logs to delete.")
        approval = _add_approval(
            state, "delete-logs", f"Delete all {total} log entr"
            f"{'y' if total == 1 else 'ies'}", "high",
            "Every water, sleep, steps, workout, and mood log is deleted. "
            "Habits stay. This cannot be undone.", now)
        return result("approval", "request approval to delete logs",
                      _approval_reply(approval))

    match = re.match(r"add habit (.+?)(?: (daily|weekdays|(\d+) times "
                     r"(?:a|per) week))?$", text, re.I)
    if match:
        name = match.group(1).strip()
        frequency = "daily"
        target = 7
        if match.group(3):
            target = int(match.group(3))
            if target < 1 or target > 7:
                return result("habit", "validate target",
                              "A weekly target must be between 1 and 7 "
                              "times a week, so I saved nothing.", False)
            frequency = "weekly"
        elif match.group(2) and match.group(2).lower() == "weekdays":
            frequency, target = "weekdays", 5
        existing = _find_habit(state, name)
        if existing and existing["name"].lower() == name.lower():
            return result("habit", "check duplicate",
                          f"A habit called {name} already exists, so I "
                          "did not add a duplicate.")
        state["counters"]["habit"] += 1
        habit = {"id": state["counters"]["habit"], "name": name,
                 "frequency": frequency, "targetPerWeek": target}
        state["habits"].append(habit)
        verified = _find_habit(state, name) is not None
        return result("habit", f"add habit {name}",
                      f"Habit saved: {name}, {_frequency_label(habit)} "
                      f"(target {_target(habit)} check ins a week). Say "
                      f"done {name} when you do it.", verified)
    if low in ("habits", "list habits", "my habits"):
        if not state["habits"]:
            return result("habit", "list habits",
                          "No habits saved yet. Say: add habit morning "
                          "stretch daily.")
        monday, sunday = _week_bounds(today)
        lines = []
        for habit in state["habits"]:
            done = len(_checkins_between(state, habit["id"], monday, sunday))
            lines.append(f"{habit['name']} ({_frequency_label(habit)}): "
                         f"{done} of {_target(habit)} this week, streak "
                         f"{_streak(state, habit, today)} day(s).")
        return result("habit", "list habits", "\n".join(lines))
    match = re.match(r"delete habit (.+)$", text, re.I)
    if match:
        habit = _find_habit(state, match.group(1))
        if not habit:
            return result("habit", "find habit",
                          "No habit with that name. Say habits to see "
                          "them.", False)
        state["habits"] = [h for h in state["habits"]
                           if h["id"] != habit["id"]]
        state["checkIns"] = [c for c in state["checkIns"]
                             if c["habitId"] != habit["id"]]
        verified = _find_habit(state, habit["name"]) is None
        return result("habit", "delete habit",
                      f"Deleted habit: {habit['name']}, with its check "
                      "ins, verified gone.", verified)

    match = re.match(r"done reminder (\d+)$", low)
    if match:
        item = next((r for r in state["reminders"]
                     if r["id"] == int(match.group(1))), None)
        if not item:
            return result("reminder", "find reminder",
                          "No reminder with that number.", False)
        item["done"] = True
        return result("reminder", "complete reminder",
                      f"Done: {item['title']}.", item["done"])
    match = re.match(r"cancel reminder (\d+)$", low)
    if match:
        item = next((r for r in state["reminders"]
                     if r["id"] == int(match.group(1))), None)
        if not item:
            return result("reminder", "find reminder",
                          "No reminder with that number.", False)
        state["reminders"] = [r for r in state["reminders"]
                              if r["id"] != item["id"]]
        verified = all(r["id"] != item["id"] for r in state["reminders"])
        return result("reminder", "cancel reminder",
                      f"Cancelled reminder: {item['title']}.", verified)

    match = re.match(r"(?:done|check in|checkin|completed) (.+)$", text, re.I)
    if match:
        habit = _find_habit(state, match.group(1))
        if not habit:
            return result("habit", "find habit",
                          "No habit with that name. Say habits to see "
                          "them, or add habit <name> daily first.", False)
        already = any(c["habitId"] == habit["id"]
                      and c["date"] == today.isoformat()
                      for c in state["checkIns"])
        if already:
            return result("habit", "check duplicate check in",
                          f"{habit['name']} is already checked in today, "
                          "so I did not count it twice. Streak: "
                          f"{_streak(state, habit, today)} day(s).")
        state["counters"]["checkIn"] += 1
        state["checkIns"].append(
            {"id": state["counters"]["checkIn"], "habitId": habit["id"],
             "date": today.isoformat()})
        monday, sunday = _week_bounds(today)
        done = len(_checkins_between(state, habit["id"], monday, sunday))
        verified = any(c["habitId"] == habit["id"]
                       and c["date"] == today.isoformat()
                       for c in state["checkIns"])
        return result("habit", f"check in {habit['name']}",
                      f"Checked in: {habit['name']} for today. That is "
                      f"{done} of {_target(habit)} this week. Streak: "
                      f"{_streak(state, habit, today)} day(s).", verified)
    match = re.match(r"streak (.+)$", text, re.I)
    if match:
        habit = _find_habit(state, match.group(1))
        if not habit:
            return result("habit", "find habit",
                          "No habit with that name. Say habits to see "
                          "them.", False)
        return result("habit", "streak",
                      f"{habit['name']} streak: "
                      f"{_streak(state, habit, today)} day(s) in a row.")
    if low in ("habit progress", "habits progress", "progress this week",
               "habit progress this week"):
        if not state["habits"]:
            return result("habit", "habit progress",
                          "No habits saved yet, so there is no progress "
                          "to show.")
        monday, sunday = _week_bounds(today)
        lines = [f"Habit progress this week ({monday.isoformat()} to "
                 f"{sunday.isoformat()}):"]
        for habit in state["habits"]:
            done = len(_checkins_between(state, habit["id"], monday, sunday))
            target = _target(habit)
            left = max(0, target - done)
            lines.append(f"{habit['name']}: {done} of {target} "
                         f"({_frequency_label(habit)}), {left} to go.")
        return result("habit", "habit progress", "\n".join(lines))

    match = re.match(r"(?:log water|drank) (-?[\d.]+) (glasses|glass|ml)$",
                     low)
    if match:
        amount = float(match.group(1))
        glasses = amount / ML_PER_GLASS if match.group(2) == "ml" else amount
        if amount <= 0 or glasses > 50:
            return result("water", "validate water",
                          "Water must be a positive, sensible amount, so "
                          "I logged nothing.", False)
        glasses = round(glasses, 2)
        state["counters"]["log"] += 1
        state["water"].append({"id": state["counters"]["log"],
                               "date": today.isoformat(),
                               "glasses": glasses})
        total = sum(e["glasses"] for e in state["water"]
                    if e["date"] == today.isoformat())
        goal = _goal(state, "water goal", DEFAULT_WATER_GOAL)
        verified = any(e["date"] == today.isoformat()
                       and e["glasses"] == glasses for e in state["water"])
        note = (f" ({_fmt(amount)} ml counts as {_fmt(glasses)} glasses "
                f"at {ML_PER_GLASS} ml a glass.)"
                if match.group(2) == "ml" else "")
        return result("water", "log water",
                      f"Logged {_fmt(glasses)} glasses of water.{note} "
                      f"Today: {_fmt(total)} of {goal} glasses goal.",
                      verified)
    if low in ("water today", "water"):
        total = sum(e["glasses"] for e in state["water"]
                    if e["date"] == today.isoformat())
        goal = _goal(state, "water goal", DEFAULT_WATER_GOAL)
        if not total:
            return result("water", "water today",
                          f"No water logged today yet. Goal: {goal} "
                          "glasses. Say: log water 1 glass.")
        left = max(0, goal - total)
        return result("water", "water today",
                      f"Water today: {_fmt(total)} of {goal} glasses "
                      f"goal, {_fmt(left)} to go.")

    match = re.match(r"log sleep (-?[\d.]+)(?: hours| hrs| h)?$", low)
    if match:
        hours = float(match.group(1))
        if hours <= 0 or hours > 24:
            return result("sleep", "validate sleep",
                          "Sleep must be above 0 and at most 24 hours, "
                          "so I logged nothing.", False)
        state["counters"]["log"] += 1
        state["sleep"].append({"id": state["counters"]["log"],
                               "date": today.isoformat(), "hours": hours})
        verified = state["sleep"][-1]["hours"] == hours
        return result("sleep", "log sleep",
                      f"Logged {_fmt(hours)} hours of sleep for today. "
                      "Say sleep average to see the pattern.", verified)
    if low in ("sleep average", "sleep", "last sleep"):
        if not state["sleep"]:
            return result("sleep", "sleep average",
                          "No sleep logged yet, so there is no average "
                          "to show. Say: log sleep 7.5 hours.")
        recent = state["sleep"][-7:]
        avg = sum(e["hours"] for e in recent) / len(recent)
        last = state["sleep"][-1]
        return result("sleep", "sleep average",
                      f"Sleep average across the last {len(recent)} "
                      f"logged night(s): {_fmt(round(avg, 2))} hours. "
                      f"Most recent: {_fmt(last['hours'])} hours on "
                      f"{last['date']}.")

    match = re.match(r"log steps (-?[\d,]+)$", low)
    if match:
        steps = int(match.group(1).replace(",", ""))
        if steps <= 0:
            return result("steps", "validate steps",
                          "Steps must be a positive number, so I logged "
                          "nothing.", False)
        state["counters"]["log"] += 1
        state["steps"].append({"id": state["counters"]["log"],
                               "date": today.isoformat(), "steps": steps})
        total = sum(e["steps"] for e in state["steps"]
                    if e["date"] == today.isoformat())
        goal = _goal(state, "step goal", DEFAULT_STEP_GOAL)
        verified = state["steps"][-1]["steps"] == steps
        return result("steps", "log steps",
                      f"Logged {steps:,} steps. Today: {total:,} of "
                      f"{goal:,} steps goal.", verified)
    if low in ("steps today", "steps"):
        total = sum(e["steps"] for e in state["steps"]
                    if e["date"] == today.isoformat())
        goal = _goal(state, "step goal", DEFAULT_STEP_GOAL)
        if not total:
            return result("steps", "steps today",
                          f"No steps logged today yet. Goal: {goal:,} "
                          "steps. Say: log steps 6500.")
        return result("steps", "steps today",
                      f"Steps today: {total:,} of {goal:,} goal, "
                      f"{max(0, goal - total):,} to go.")
    if low == "steps this week":
        monday, sunday = _week_bounds(today)
        entries = _logs_between(state["steps"], monday, sunday)
        if not entries:
            return result("steps", "steps this week",
                          "No steps logged this week yet.")
        goal = _goal(state, "step goal", DEFAULT_STEP_GOAL)
        total = sum(e["steps"] for e in entries)
        return result("steps", "steps this week",
                      f"Steps this week: {total:,} across "
                      f"{len({e['date'] for e in entries})} day(s). "
                      f"Daily goal: {goal:,}.")

    match = re.match(r"log workout (.+?) (-?[\d]+) (?:minutes|minute|mins|min)$",
                     text, re.I)
    if match:
        kind = match.group(1).strip()
        minutes = int(match.group(2))
        if minutes <= 0 or minutes > 1440:
            return result("workout", "validate workout",
                          "Workout minutes must be between 1 and 1440, "
                          "so I logged nothing.", False)
        state["counters"]["log"] += 1
        state["workouts"].append({"id": state["counters"]["log"],
                                  "date": today.isoformat(),
                                  "type": kind, "minutes": minutes})
        monday, sunday = _week_bounds(today)
        week = _logs_between(state["workouts"], monday, sunday)
        verified = state["workouts"][-1]["minutes"] == minutes
        return result("workout", "log workout",
                      f"Logged workout: {kind}, {minutes} minutes. This "
                      f"week: {len(week)} session(s), "
                      f"{sum(e['minutes'] for e in week)} minutes total.",
                      verified)
    if low in ("workouts this week", "workouts"):
        monday, sunday = _week_bounds(today)
        week = _logs_between(state["workouts"], monday, sunday)
        if not week:
            return result("workout", "workouts this week",
                          "No workouts logged this week yet. Say: log "
                          "workout run 30 minutes.")
        lines = [f"{e['date']} {e['type']}: {e['minutes']} minutes"
                 for e in week]
        return result("workout", "workouts this week",
                      f"Workouts this week: {len(week)} session(s), "
                      f"{sum(e['minutes'] for e in week)} minutes "
                      "total.\n" + "\n".join(lines))

    match = re.match(r"log mood (-?\d+) energy (-?\d+)$", low)
    if match:
        mood, energy = int(match.group(1)), int(match.group(2))
        if not (1 <= mood <= 10 and 1 <= energy <= 10):
            return result("mood", "validate mood",
                          "Mood and energy are each scored from 1 to 10, "
                          "so I logged nothing. Try: log mood 7 energy 6.",
                          False)
        state["counters"]["log"] += 1
        state["mood"].append({"id": state["counters"]["log"],
                              "date": today.isoformat(), "mood": mood,
                              "energy": energy})
        verified = state["mood"][-1]["mood"] == mood
        return result("mood", "log mood",
                      f"Logged mood {mood} of 10, energy {energy} of 10 "
                      "for today. Say mood trend to see the pattern.",
                      verified)
    if low in ("mood trend", "mood"):
        if not state["mood"]:
            return result("mood", "mood trend",
                          "No mood logged yet, so there is no trend to "
                          "show. Say: log mood 7 energy 6.")
        recent = state["mood"][-7:]
        mood_avg = sum(e["mood"] for e in recent) / len(recent)
        energy_avg = sum(e["energy"] for e in recent) / len(recent)
        return result("mood", "mood trend",
                      f"Mood trend across the last {len(recent)} "
                      f"entr{'y' if len(recent) == 1 else 'ies'}: mood "
                      f"average {_fmt(round(mood_avg, 2))} of 10, energy "
                      f"average {_fmt(round(energy_avg, 2))} of 10. "
                      + DISCLAIMER)

    if low in ("weekly report", "health report", "report"):
        return result("report", "weekly health report",
                      weekly_report(state, today))
    if low in ("plan my week", "plan week", "week plan"):
        if not state["habits"]:
            return result("plan", "plan my week",
                          "No habits saved yet, so there is nothing to "
                          "spread across the week. Say: add habit gym 3 "
                          "times a week.")
        by_day = {day: [] for day in range(7)}
        for habit in state["habits"]:
            if habit["frequency"] == "daily":
                days = WEEK_SPREAD[7]
            elif habit["frequency"] == "weekdays":
                days = WEEK_SPREAD[5]
            else:
                days = WEEK_SPREAD[habit["targetPerWeek"]]
            for day in days:
                by_day[day].append(habit["name"])
        lines = ["A simple spread for your week, based only on the "
                 "targets you set:"]
        for day in range(7):
            items = ", ".join(by_day[day]) if by_day[day] else "rest day"
            lines.append(f"{DAY_NAMES[day]}: {items}")
        lines.append("Move any of it around to fit your life. "
                     + DISCLAIMER)
        return result("plan", "plan my week", "\n".join(lines))

    if low == "approvals":
        pending = [a for a in state["approvals"] if a["status"] == "pending"]
        if not pending:
            return result("approval", "list approvals",
                          "No approvals waiting.")
        lines = [f"#{a['id']} [{a['risk']}] {a['title']} - "
                 f"{a['consequence']}" for a in pending]
        return result("approval", "list approvals", "\n".join(lines))
    match = re.match(r"(approve|reject) (\d+)$", low)
    if match:
        approval = next((a for a in state["approvals"]
                         if a["id"] == int(match.group(2))), None)
        if not approval or approval["status"] != "pending":
            return result("approval", "find approval",
                          "No pending approval with that number.", False)
        if match.group(1) == "reject":
            approval["status"] = "rejected"
            return result("approval", "reject",
                          f"Rejected: {approval['title']}. Nothing changed.",
                          approval["status"] == "rejected")
        approval["status"] = "approved"
        if approval["kind"] == "delete-habits":
            count = len(state["habits"])
            state["habits"], state["checkIns"] = [], []
            return result("approval", "delete habits",
                          f"Approved and done: {count} habit(s) and their "
                          "check ins deleted, verified empty.",
                          len(state["habits"]) == 0)
        if approval["kind"] == "delete-logs":
            for key in ("water", "sleep", "steps", "workouts", "mood"):
                state[key] = []
            empty = all(not state[k] for k in
                        ("water", "sleep", "steps", "workouts", "mood"))
            return result("approval", "delete logs",
                          "Approved and done: all logs deleted, verified "
                          "empty. Habits stayed.", empty)
        if approval["kind"] == "clear-memory":
            state["preferences"] = {}
            return result("approval", "clear memory",
                          "Approved and done: remembered preferences "
                          "cleared, verified empty.",
                          len(state["preferences"]) == 0)
        return result("approval", "approve",
                      f"Approved: {approval['title']}.")
    match = re.match(r"snooze approval (\d+)$", low)
    if match:
        approval = next((a for a in state["approvals"]
                         if a["id"] == int(match.group(1))), None)
        if not approval or approval["status"] != "pending":
            return result("approval", "find approval",
                          "No pending approval with that number.", False)
        approval["snoozedUntil"] = (now + timedelta(hours=24)).isoformat()
        approval["createdAt"] = now.isoformat()
        return result("approval", "snooze approval",
                      f"Snoozed approval #{approval['id']} for 24 hours. "
                      "It stays pending and nothing has changed.")
    match = re.match(r"edit approval (\d+) (.+)$", text, re.I)
    if match:
        approval = next((a for a in state["approvals"]
                         if a["id"] == int(match.group(1))), None)
        if not approval or approval["status"] != "pending":
            return result("approval", "find approval",
                          "No pending approval with that number.", False)
        approval["note"] = match.group(2).strip()
        return result("approval", "edit approval note",
                      f"Note saved on approval #{approval['id']}: "
                      f"{approval['note']}. It is still pending your yes.")

    match = re.match(r"remind me (tomorrow|today) to (.+)$", text, re.I)
    if match:
        due = today + timedelta(
            days=1 if match.group(1).lower() == "tomorrow" else 0)
        title = match.group(2).strip()
        state["counters"]["reminder"] += 1
        state["reminders"].append(
            {"id": state["counters"]["reminder"], "title": title,
             "due": due.isoformat(), "done": False})
        verified = any(r["title"] == title and not r["done"]
                       for r in state["reminders"])
        return result("reminder", "add reminder",
                      f"Reminder set for {due.isoformat()}: {title}.",
                      verified)
    if low == "reminders":
        open_items = [r for r in state["reminders"] if not r["done"]]
        if not open_items:
            return result("reminder", "list reminders", "No open reminders.")
        return result("reminder", "list reminders", "\n".join(
            f"#{r['id']} {r['due']} {r['title']}" for r in open_items))

    match = re.match(r"follow up on (.+)$", text, re.I)
    if match:
        title = match.group(1).strip()
        state["counters"]["followUp"] += 1
        state["followUps"].append(
            {"id": state["counters"]["followUp"], "title": title,
             "done": False, "createdAt": now.isoformat()})
        verified = any(f["title"] == title and not f["done"]
                       for f in state["followUps"])
        return result("followup", "add follow up",
                      f"Follow up saved: {title}. It stays open until "
                      "you resolve it.", verified)
    if low in ("follow ups", "followups"):
        open_items = [f for f in state["followUps"] if not f["done"]]
        if not open_items:
            return result("followup", "list follow ups",
                          "No open follow ups.")
        return result("followup", "list follow ups", "\n".join(
            f"#{f['id']} {f['title']}" for f in open_items))
    match = re.match(r"resolve follow up (\d+)$", low)
    if match:
        item = next((f for f in state["followUps"]
                     if f["id"] == int(match.group(1))), None)
        if not item:
            return result("followup", "find follow up",
                          "No follow up with that number.", False)
        item["done"] = True
        return result("followup", "resolve follow up",
                      f"Resolved: {item['title']}.", item["done"])

    if low in ("briefing", "daily briefing"):
        return result("briefing", "daily health briefing",
                      briefing(state, now))

    answer = gemini_text if gemini_text is not None else gemini_answer(
        text, state["preferences"])
    if answer:
        return result("gemini", "ask Gemini", answer, True, "live")
    return result(
        "demo", "offline demo fallback",
        "Offline demo mode: no working Gemini key, so I cannot answer "
        "general questions, and I never diagnose or give medical advice "
        "in any mode. Every local tracking tool still works. Type help "
        "to see them, or set GEMINI_API_KEY in the environment for live "
        "answers. For medical concerns, see a clinician.", False)
