// VitalPilot Agent engine (mobile and web). Author: Aryanmouli Cherupalli.
// MIT License. Mirrors desktop/agent.py: habits with daily, weekday, or
// N times a week targets, check ins, streaks, weekly progress, water,
// sleep, steps, workout, and mood logs, a weekly report from actual
// logs only, a deterministic week planner, memory, approval inbox,
// reminders, follow ups, daily briefing. Gemini governs general
// questions when a key is present; otherwise the app says plainly that
// it is in offline demo mode. Tracking only, not medical advice. For
// medical concerns, see a clinician.

const APPROVAL_EXPIRY_HOURS = 48;
const DISCLAIMER = 'Tracking only, not medical advice. For medical concerns, see a clinician.';
const DEFAULT_WATER_GOAL = 8;
const DEFAULT_STEP_GOAL = 8000;
const ML_PER_GLASS = 250;
const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const WEEK_SPREAD = {
  1: [0], 2: [0, 3], 3: [0, 2, 4], 4: [0, 1, 3, 5],
  5: [0, 1, 2, 3, 4], 6: [0, 1, 2, 3, 4, 5], 7: [0, 1, 2, 3, 4, 5, 6],
};

const HELP_TEXT = `VitalPilot commands, in plain words:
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
Tracking only, not medical advice. For medical concerns, see a clinician.`;

function blankState() {
  return {
    preferences: {}, habits: [], checkIns: [], water: [], sleep: [],
    steps: [], workouts: [], mood: [], approvals: [], reminders: [],
    followUps: [],
    counters: { habit: 0, checkIn: 0, log: 0, approval: 0, reminder: 0, followUp: 0 },
  };
}

const dayMs = 86400000;
const isoDay = (d) => d.toISOString().slice(0, 10);
const parseDay = (s) => {
  const d = new Date(`${s}T00:00:00Z`);
  return Number.isNaN(d.getTime()) || isoDay(d) !== s ? null : d;
};
const fmt = (v) => (Number(v) === Math.trunc(Number(v))
  ? String(Math.trunc(Number(v)))
  : String(Math.round(Number(v) * 100) / 100));
const commas = (v) => Number(v).toLocaleString('en-US');

function weekBounds(today) {
  const dow = (today.getUTCDay() + 6) % 7; // Monday = 0
  const monday = new Date(today.getTime() - dow * dayMs);
  return [monday, new Date(monday.getTime() + 6 * dayMs)];
}

function goal(state, needle, fallback) {
  for (const [key, value] of Object.entries(state.preferences)) {
    if (key.includes(needle)) {
      const m = String(value).match(/[\d,]+/);
      if (m) return parseInt(m[0].replace(/,/g, ''), 10);
    }
  }
  return fallback;
}

const findHabit = (state, name) => {
  const n = name.trim().toLowerCase();
  return state.habits.find((h) => h.name.toLowerCase() === n)
    || state.habits.find((h) => h.name.toLowerCase().includes(n)) || null;
};
const target = (h) => (h.frequency === 'daily' ? 7
  : h.frequency === 'weekdays' ? 5 : h.targetPerWeek);
const frequencyLabel = (h) => (h.frequency === 'daily' ? 'daily'
  : h.frequency === 'weekdays' ? 'weekdays' : `${h.targetPerWeek} times a week`);
const checkInsBetween = (state, habitId, start, end) => state.checkIns.filter(
  (c) => c.habitId === habitId && c.date >= isoDay(start) && c.date <= isoDay(end));
const logsBetween = (entries, start, end) => entries.filter(
  (e) => e.date >= isoDay(start) && e.date <= isoDay(end));

function streak(state, habit, today) {
  const days = new Set(state.checkIns.filter((c) => c.habitId === habit.id)
    .map((c) => c.date));
  let cursor = days.has(isoDay(today)) ? today : new Date(today.getTime() - dayMs);
  let count = 0;
  while (days.has(isoDay(cursor))) {
    count += 1;
    cursor = new Date(cursor.getTime() - dayMs);
  }
  return count;
}

function addApproval(state, kind, title, risk, consequence, now) {
  state.counters.approval += 1;
  const approval = {
    id: state.counters.approval, kind, title, risk, consequence,
    status: 'pending', createdAt: now.toISOString(), snoozedUntil: null, note: '',
  };
  state.approvals.push(approval);
  return approval;
}

const approvalReply = (a) =>
  `Approval needed (#${a.id}, risk: ${a.risk}): ${a.title}. ${a.consequence} ` +
  `Say approve ${a.id}, reject ${a.id}, or snooze approval ${a.id}. ` +
  `It expires in ${APPROVAL_EXPIRY_HOURS} hours if you do nothing.`;

function weeklyReport(state, today) {
  const [monday, sunday] = weekBounds(today);
  const lines = [`Weekly health report, ${isoDay(monday)} to ${isoDay(sunday)}, from your actual logs only.`];
  if (state.habits.length) {
    let doneTotal = 0;
    let targetTotal = 0;
    for (const habit of state.habits) {
      const done = checkInsBetween(state, habit.id, monday, sunday).length;
      doneTotal += Math.min(done, target(habit));
      targetTotal += target(habit);
      lines.push(`Habit ${habit.name}: ${done} of ${target(habit)} check ins this week.`);
    }
    const pct = targetTotal ? Math.round((100 * doneTotal) / targetTotal) : 0;
    lines.push(`Habits overall: ${doneTotal} of ${targetTotal} target check ins (${pct} percent).`);
  } else {
    lines.push('No habits saved yet, so there is no habit progress to report.');
  }
  const water = logsBetween(state.water, monday, sunday);
  lines.push(water.length
    ? `Water: ${fmt(water.reduce((s, e) => s + e.glasses, 0))} glasses logged across ${new Set(water.map((e) => e.date)).size} day(s) this week.`
    : 'No water logged this week.');
  const sleep = logsBetween(state.sleep, monday, sunday);
  lines.push(sleep.length
    ? `Sleep: average ${fmt(sleep.reduce((s, e) => s + e.hours, 0) / sleep.length)} hours across ${sleep.length} logged night(s).`
    : 'No sleep logged this week.');
  const steps = logsBetween(state.steps, monday, sunday);
  lines.push(steps.length
    ? `Steps: ${commas(steps.reduce((s, e) => s + e.steps, 0))} logged this week.`
    : 'No steps logged this week.');
  const workouts = logsBetween(state.workouts, monday, sunday);
  lines.push(workouts.length
    ? `Workouts: ${workouts.length} session(s), ${workouts.reduce((s, e) => s + e.minutes, 0)} minutes total.`
    : 'No workouts logged this week.');
  const mood = logsBetween(state.mood, monday, sunday);
  lines.push(mood.length
    ? `Mood: average ${fmt(mood.reduce((s, e) => s + e.mood, 0) / mood.length)} of 10, energy average ${fmt(mood.reduce((s, e) => s + e.energy, 0) / mood.length)} of 10, across ${mood.length} entr${mood.length === 1 ? 'y' : 'ies'}.`
    : 'No mood logged this week.');
  lines.push(DISCLAIMER);
  return lines.join('\n');
}

function briefing(state, now) {
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  const lines = [`Health briefing for ${isoDay(today)}.`];
  if (state.habits.length) {
    const doneIds = new Set(state.checkIns.filter((c) => c.date === isoDay(today))
      .map((c) => c.habitId));
    lines.push(`Habits checked in today: ${doneIds.size} of ${state.habits.length}.`);
    const waiting = state.habits.filter((h) => !doneIds.has(h.id)).map((h) => h.name);
    if (waiting.length) lines.push(`Still open today: ${waiting.join(', ')}.`);
  } else {
    lines.push('No habits saved yet. Say: add habit morning stretch daily.');
  }
  const waterGoal = goal(state, 'water goal', DEFAULT_WATER_GOAL);
  const waterToday = state.water.filter((e) => e.date === isoDay(today))
    .reduce((s, e) => s + e.glasses, 0);
  lines.push(`Water today: ${fmt(waterToday)} of ${waterGoal} glasses goal.`);
  const due = state.reminders.filter((r) => !r.done && parseDay(r.due) <= today);
  if (due.length) lines.push(`Reminders due: ${due.map((r) => r.title).join('; ')}.`);
  const openFollow = state.followUps.filter((f) => !f.done);
  if (openFollow.length) {
    lines.push(`Open follow ups: ${openFollow.map((f) => f.title).join('; ')}.`);
  }
  const pending = state.approvals.filter((a) => a.status === 'pending');
  if (pending.length) lines.push(`${pending.length} approval(s) waiting. Say approvals.`);
  lines.push(DISCLAIMER);
  return lines.join('\n');
}

function handle(state, command, options = {}) {
  const now = options.now ? new Date(options.now) : new Date();
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  for (const a of state.approvals) {
    if (a.status === 'pending'
      && now - new Date(a.createdAt) > APPROVAL_EXPIRY_HOURS * 3600000) {
      a.status = 'expired';
    }
  }
  const text = String(command).trim().split(/\s+/).join(' ');
  const low = text.toLowerCase();
  const result = (tool, plan, reply, verified = true, mode = 'demo') =>
    ({ state, tool, plan, reply, verified, mode });
  let m;

  if (!text || low === 'help' || low === 'commands') {
    return result('help', 'show commands', HELP_TEXT);
  }
  if (low === 'voice') {
    return result('voice', 'voice fallback',
      'Voice input is not available in this route, so typed input stays on. The web app offers voice buttons where the browser speech tools exist.');
  }

  m = text.match(/^remember (.+?) is (.+)$/i);
  if (m) {
    const key = m[1].trim().toLowerCase();
    state.preferences[key] = m[2].trim();
    return result('memory', `remember ${key}`,
      `Remembered: ${key} is ${state.preferences[key]}.`,
      state.preferences[key] === m[2].trim());
  }
  if (['what do you remember', 'memory', 'preferences'].includes(low)) {
    const entries = Object.entries(state.preferences).sort();
    if (!entries.length) {
      return result('memory', 'show memory',
        'Nothing remembered yet. Say: remember my water goal is 10.');
    }
    return result('memory', 'show memory',
      `What I remember:\n${entries.map(([k, v]) => `${k}: ${v}`).join('\n')}`);
  }
  if (low === 'forget everything' || low === 'clear memory') {
    const approval = addApproval(state, 'clear-memory',
      'Clear all remembered preferences', 'medium',
      'Every remembered preference is deleted. Habits and logs stay.', now);
    return result('approval', 'request approval to clear memory', approvalReply(approval));
  }
  if (low === 'delete all habits') {
    if (!state.habits.length) {
      return result('approval', 'check habits', 'There are no habits to delete.');
    }
    const approval = addApproval(state, 'delete-habits',
      `Delete all ${state.habits.length} habit(s)`, 'high',
      'Every habit and its check ins are deleted. Water, sleep, steps, workout, and mood logs stay. This cannot be undone.', now);
    return result('approval', 'request approval to delete habits', approvalReply(approval));
  }
  if (low === 'delete all logs') {
    const total = ['water', 'sleep', 'steps', 'workouts', 'mood']
      .reduce((s, k) => s + state[k].length, 0);
    if (!total) return result('approval', 'check logs', 'There are no logs to delete.');
    const approval = addApproval(state, 'delete-logs',
      `Delete all ${total} log entr${total === 1 ? 'y' : 'ies'}`, 'high',
      'Every water, sleep, steps, workout, and mood log is deleted. Habits stay. This cannot be undone.', now);
    return result('approval', 'request approval to delete logs', approvalReply(approval));
  }

  m = text.match(/^add habit (.+?)(?: (daily|weekdays|(\d+) times (?:a|per) week))?$/i);
  if (m) {
    const name = m[1].trim();
    let frequency = 'daily';
    let targetPerWeek = 7;
    if (m[3]) {
      targetPerWeek = parseInt(m[3], 10);
      if (targetPerWeek < 1 || targetPerWeek > 7) {
        return result('habit', 'validate target',
          'A weekly target must be between 1 and 7 times a week, so I saved nothing.', false);
      }
      frequency = 'weekly';
    } else if (m[2] && m[2].toLowerCase() === 'weekdays') {
      frequency = 'weekdays';
      targetPerWeek = 5;
    }
    const existing = findHabit(state, name);
    if (existing && existing.name.toLowerCase() === name.toLowerCase()) {
      return result('habit', 'check duplicate',
        `A habit called ${name} already exists, so I did not add a duplicate.`);
    }
    state.counters.habit += 1;
    const habit = { id: state.counters.habit, name, frequency, targetPerWeek };
    state.habits.push(habit);
    return result('habit', `add habit ${name}`,
      `Habit saved: ${name}, ${frequencyLabel(habit)} (target ${target(habit)} check ins a week). Say done ${name} when you do it.`,
      findHabit(state, name) !== null);
  }
  if (['habits', 'list habits', 'my habits'].includes(low)) {
    if (!state.habits.length) {
      return result('habit', 'list habits',
        'No habits saved yet. Say: add habit morning stretch daily.');
    }
    const [monday, sunday] = weekBounds(today);
    return result('habit', 'list habits', state.habits.map((h) =>
      `${h.name} (${frequencyLabel(h)}): ${checkInsBetween(state, h.id, monday, sunday).length} of ${target(h)} this week, streak ${streak(state, h, today)} day(s).`).join('\n'));
  }
  m = text.match(/^delete habit (.+)$/i);
  if (m) {
    const habit = findHabit(state, m[1]);
    if (!habit) {
      return result('habit', 'find habit', 'No habit with that name. Say habits to see them.', false);
    }
    state.habits = state.habits.filter((h) => h.id !== habit.id);
    state.checkIns = state.checkIns.filter((c) => c.habitId !== habit.id);
    return result('habit', 'delete habit',
      `Deleted habit: ${habit.name}, with its check ins, verified gone.`,
      findHabit(state, habit.name) === null);
  }

  m = low.match(/^done reminder (\d+)$/);
  if (m) {
    const item = state.reminders.find((r) => r.id === parseInt(m[1], 10));
    if (!item) return result('reminder', 'find reminder', 'No reminder with that number.', false);
    item.done = true;
    return result('reminder', 'complete reminder', `Done: ${item.title}.`, item.done);
  }
  m = low.match(/^cancel reminder (\d+)$/);
  if (m) {
    const item = state.reminders.find((r) => r.id === parseInt(m[1], 10));
    if (!item) return result('reminder', 'find reminder', 'No reminder with that number.', false);
    state.reminders = state.reminders.filter((r) => r.id !== item.id);
    return result('reminder', 'cancel reminder', `Cancelled reminder: ${item.title}.`,
      state.reminders.every((r) => r.id !== item.id));
  }

  m = text.match(/^(?:done|check in|checkin|completed) (.+)$/i);
  if (m) {
    const habit = findHabit(state, m[1]);
    if (!habit) {
      return result('habit', 'find habit',
        'No habit with that name. Say habits to see them, or add habit <name> daily first.', false);
    }
    const already = state.checkIns.some(
      (c) => c.habitId === habit.id && c.date === isoDay(today));
    if (already) {
      return result('habit', 'check duplicate check in',
        `${habit.name} is already checked in today, so I did not count it twice. Streak: ${streak(state, habit, today)} day(s).`);
    }
    state.counters.checkIn += 1;
    state.checkIns.push({ id: state.counters.checkIn, habitId: habit.id, date: isoDay(today) });
    const [monday, sunday] = weekBounds(today);
    const done = checkInsBetween(state, habit.id, monday, sunday).length;
    return result('habit', `check in ${habit.name}`,
      `Checked in: ${habit.name} for today. That is ${done} of ${target(habit)} this week. Streak: ${streak(state, habit, today)} day(s).`,
      state.checkIns.some((c) => c.habitId === habit.id && c.date === isoDay(today)));
  }
  m = text.match(/^streak (.+)$/i);
  if (m) {
    const habit = findHabit(state, m[1]);
    if (!habit) {
      return result('habit', 'find habit', 'No habit with that name. Say habits to see them.', false);
    }
    return result('habit', 'streak',
      `${habit.name} streak: ${streak(state, habit, today)} day(s) in a row.`);
  }
  if (['habit progress', 'habits progress', 'progress this week',
    'habit progress this week'].includes(low)) {
    if (!state.habits.length) {
      return result('habit', 'habit progress',
        'No habits saved yet, so there is no progress to show.');
    }
    const [monday, sunday] = weekBounds(today);
    const lines = [`Habit progress this week (${isoDay(monday)} to ${isoDay(sunday)}):`];
    for (const habit of state.habits) {
      const done = checkInsBetween(state, habit.id, monday, sunday).length;
      lines.push(`${habit.name}: ${done} of ${target(habit)} (${frequencyLabel(habit)}), ${Math.max(0, target(habit) - done)} to go.`);
    }
    return result('habit', 'habit progress', lines.join('\n'));
  }

  m = low.match(/^(?:log water|drank) (-?[\d.]+) (glasses|glass|ml)$/);
  if (m) {
    const amount = parseFloat(m[1]);
    let glasses = m[2] === 'ml' ? amount / ML_PER_GLASS : amount;
    if (amount <= 0 || glasses > 50) {
      return result('water', 'validate water',
        'Water must be a positive, sensible amount, so I logged nothing.', false);
    }
    glasses = Math.round(glasses * 100) / 100;
    state.counters.log += 1;
    state.water.push({ id: state.counters.log, date: isoDay(today), glasses });
    const total = state.water.filter((e) => e.date === isoDay(today))
      .reduce((s, e) => s + e.glasses, 0);
    const waterGoal = goal(state, 'water goal', DEFAULT_WATER_GOAL);
    const note = m[2] === 'ml'
      ? ` (${fmt(amount)} ml counts as ${fmt(glasses)} glasses at ${ML_PER_GLASS} ml a glass.)` : '';
    return result('water', 'log water',
      `Logged ${fmt(glasses)} glasses of water.${note} Today: ${fmt(total)} of ${waterGoal} glasses goal.`,
      state.water.some((e) => e.date === isoDay(today) && e.glasses === glasses));
  }
  if (low === 'water today' || low === 'water') {
    const total = state.water.filter((e) => e.date === isoDay(today))
      .reduce((s, e) => s + e.glasses, 0);
    const waterGoal = goal(state, 'water goal', DEFAULT_WATER_GOAL);
    if (!total) {
      return result('water', 'water today',
        `No water logged today yet. Goal: ${waterGoal} glasses. Say: log water 1 glass.`);
    }
    return result('water', 'water today',
      `Water today: ${fmt(total)} of ${waterGoal} glasses goal, ${fmt(Math.max(0, waterGoal - total))} to go.`);
  }

  m = low.match(/^log sleep (-?[\d.]+)(?: hours| hrs| h)?$/);
  if (m) {
    const hours = parseFloat(m[1]);
    if (hours <= 0 || hours > 24) {
      return result('sleep', 'validate sleep',
        'Sleep must be above 0 and at most 24 hours, so I logged nothing.', false);
    }
    state.counters.log += 1;
    state.sleep.push({ id: state.counters.log, date: isoDay(today), hours });
    return result('sleep', 'log sleep',
      `Logged ${fmt(hours)} hours of sleep for today. Say sleep average to see the pattern.`,
      state.sleep[state.sleep.length - 1].hours === hours);
  }
  if (['sleep average', 'sleep', 'last sleep'].includes(low)) {
    if (!state.sleep.length) {
      return result('sleep', 'sleep average',
        'No sleep logged yet, so there is no average to show. Say: log sleep 7.5 hours.');
    }
    const recent = state.sleep.slice(-7);
    const avg = recent.reduce((s, e) => s + e.hours, 0) / recent.length;
    const last = state.sleep[state.sleep.length - 1];
    return result('sleep', 'sleep average',
      `Sleep average across the last ${recent.length} logged night(s): ${fmt(avg)} hours. Most recent: ${fmt(last.hours)} hours on ${last.date}.`);
  }

  m = low.match(/^log steps (-?[\d,]+)$/);
  if (m) {
    const steps = parseInt(m[1].replace(/,/g, ''), 10);
    if (steps <= 0) {
      return result('steps', 'validate steps',
        'Steps must be a positive number, so I logged nothing.', false);
    }
    state.counters.log += 1;
    state.steps.push({ id: state.counters.log, date: isoDay(today), steps });
    const total = state.steps.filter((e) => e.date === isoDay(today))
      .reduce((s, e) => s + e.steps, 0);
    const stepGoal = goal(state, 'step goal', DEFAULT_STEP_GOAL);
    return result('steps', 'log steps',
      `Logged ${commas(steps)} steps. Today: ${commas(total)} of ${commas(stepGoal)} steps goal.`,
      state.steps[state.steps.length - 1].steps === steps);
  }
  if (low === 'steps today' || low === 'steps') {
    const total = state.steps.filter((e) => e.date === isoDay(today))
      .reduce((s, e) => s + e.steps, 0);
    const stepGoal = goal(state, 'step goal', DEFAULT_STEP_GOAL);
    if (!total) {
      return result('steps', 'steps today',
        `No steps logged today yet. Goal: ${commas(stepGoal)} steps. Say: log steps 6500.`);
    }
    return result('steps', 'steps today',
      `Steps today: ${commas(total)} of ${commas(stepGoal)} goal, ${commas(Math.max(0, stepGoal - total))} to go.`);
  }
  if (low === 'steps this week') {
    const [monday, sunday] = weekBounds(today);
    const entries = logsBetween(state.steps, monday, sunday);
    if (!entries.length) {
      return result('steps', 'steps this week', 'No steps logged this week yet.');
    }
    return result('steps', 'steps this week',
      `Steps this week: ${commas(entries.reduce((s, e) => s + e.steps, 0))} across ${new Set(entries.map((e) => e.date)).size} day(s). Daily goal: ${commas(goal(state, 'step goal', DEFAULT_STEP_GOAL))}.`);
  }

  m = text.match(/^log workout (.+?) (-?\d+) (?:minutes|minute|mins|min)$/i);
  if (m) {
    const kind = m[1].trim();
    const minutes = parseInt(m[2], 10);
    if (minutes <= 0 || minutes > 1440) {
      return result('workout', 'validate workout',
        'Workout minutes must be between 1 and 1440, so I logged nothing.', false);
    }
    state.counters.log += 1;
    state.workouts.push({
      id: state.counters.log, date: isoDay(today), type: kind, minutes,
    });
    const [monday, sunday] = weekBounds(today);
    const week = logsBetween(state.workouts, monday, sunday);
    return result('workout', 'log workout',
      `Logged workout: ${kind}, ${minutes} minutes. This week: ${week.length} session(s), ${week.reduce((s, e) => s + e.minutes, 0)} minutes total.`,
      state.workouts[state.workouts.length - 1].minutes === minutes);
  }
  if (low === 'workouts this week' || low === 'workouts') {
    const [monday, sunday] = weekBounds(today);
    const week = logsBetween(state.workouts, monday, sunday);
    if (!week.length) {
      return result('workout', 'workouts this week',
        'No workouts logged this week yet. Say: log workout run 30 minutes.');
    }
    return result('workout', 'workouts this week',
      `Workouts this week: ${week.length} session(s), ${week.reduce((s, e) => s + e.minutes, 0)} minutes total.\n${week.map((e) => `${e.date} ${e.type}: ${e.minutes} minutes`).join('\n')}`);
  }

  m = low.match(/^log mood (-?\d+) energy (-?\d+)$/);
  if (m) {
    const mood = parseInt(m[1], 10);
    const energy = parseInt(m[2], 10);
    if (!(mood >= 1 && mood <= 10 && energy >= 1 && energy <= 10)) {
      return result('mood', 'validate mood',
        'Mood and energy are each scored from 1 to 10, so I logged nothing. Try: log mood 7 energy 6.', false);
    }
    state.counters.log += 1;
    state.mood.push({ id: state.counters.log, date: isoDay(today), mood, energy });
    return result('mood', 'log mood',
      `Logged mood ${mood} of 10, energy ${energy} of 10 for today. Say mood trend to see the pattern.`,
      state.mood[state.mood.length - 1].mood === mood);
  }
  if (low === 'mood trend' || low === 'mood') {
    if (!state.mood.length) {
      return result('mood', 'mood trend',
        'No mood logged yet, so there is no trend to show. Say: log mood 7 energy 6.');
    }
    const recent = state.mood.slice(-7);
    return result('mood', 'mood trend',
      `Mood trend across the last ${recent.length} entr${recent.length === 1 ? 'y' : 'ies'}: mood average ${fmt(recent.reduce((s, e) => s + e.mood, 0) / recent.length)} of 10, energy average ${fmt(recent.reduce((s, e) => s + e.energy, 0) / recent.length)} of 10. ${DISCLAIMER}`);
  }

  if (['weekly report', 'health report', 'report'].includes(low)) {
    return result('report', 'weekly health report', weeklyReport(state, today));
  }
  if (['plan my week', 'plan week', 'week plan'].includes(low)) {
    if (!state.habits.length) {
      return result('plan', 'plan my week',
        'No habits saved yet, so there is nothing to spread across the week. Say: add habit gym 3 times a week.');
    }
    const byDay = Array.from({ length: 7 }, () => []);
    for (const habit of state.habits) {
      const days = habit.frequency === 'daily' ? WEEK_SPREAD[7]
        : habit.frequency === 'weekdays' ? WEEK_SPREAD[5]
          : WEEK_SPREAD[habit.targetPerWeek];
      for (const day of days) byDay[day].push(habit.name);
    }
    const lines = ['A simple spread for your week, based only on the targets you set:'];
    for (let day = 0; day < 7; day += 1) {
      lines.push(`${DAY_NAMES[day]}: ${byDay[day].length ? byDay[day].join(', ') : 'rest day'}`);
    }
    lines.push(`Move any of it around to fit your life. ${DISCLAIMER}`);
    return result('plan', 'plan my week', lines.join('\n'));
  }

  if (low === 'approvals') {
    const pending = state.approvals.filter((a) => a.status === 'pending');
    if (!pending.length) return result('approval', 'list approvals', 'No approvals waiting.');
    return result('approval', 'list approvals',
      pending.map((a) => `#${a.id} [${a.risk}] ${a.title} - ${a.consequence}`).join('\n'));
  }
  m = low.match(/^(approve|reject) (\d+)$/);
  if (m) {
    const approval = state.approvals.find((a) => a.id === parseInt(m[2], 10));
    if (!approval || approval.status !== 'pending') {
      return result('approval', 'find approval', 'No pending approval with that number.', false);
    }
    if (m[1] === 'reject') {
      approval.status = 'rejected';
      return result('approval', 'reject',
        `Rejected: ${approval.title}. Nothing changed.`, approval.status === 'rejected');
    }
    approval.status = 'approved';
    if (approval.kind === 'delete-habits') {
      const count = state.habits.length;
      state.habits = [];
      state.checkIns = [];
      return result('approval', 'delete habits',
        `Approved and done: ${count} habit(s) and their check ins deleted, verified empty.`,
        state.habits.length === 0);
    }
    if (approval.kind === 'delete-logs') {
      for (const key of ['water', 'sleep', 'steps', 'workouts', 'mood']) state[key] = [];
      return result('approval', 'delete logs',
        'Approved and done: all logs deleted, verified empty. Habits stayed.',
        ['water', 'sleep', 'steps', 'workouts', 'mood'].every((k) => !state[k].length));
    }
    if (approval.kind === 'clear-memory') {
      state.preferences = {};
      return result('approval', 'clear memory',
        'Approved and done: remembered preferences cleared, verified empty.',
        Object.keys(state.preferences).length === 0);
    }
    return result('approval', 'approve', `Approved: ${approval.title}.`);
  }
  m = low.match(/^snooze approval (\d+)$/);
  if (m) {
    const approval = state.approvals.find((a) => a.id === parseInt(m[1], 10));
    if (!approval || approval.status !== 'pending') {
      return result('approval', 'find approval', 'No pending approval with that number.', false);
    }
    approval.snoozedUntil = new Date(now.getTime() + 24 * 3600000).toISOString();
    approval.createdAt = now.toISOString();
    return result('approval', 'snooze approval',
      `Snoozed approval #${approval.id} for 24 hours. It stays pending and nothing has changed.`);
  }
  m = text.match(/^edit approval (\d+) (.+)$/i);
  if (m) {
    const approval = state.approvals.find((a) => a.id === parseInt(m[1], 10));
    if (!approval || approval.status !== 'pending') {
      return result('approval', 'find approval', 'No pending approval with that number.', false);
    }
    approval.note = m[2].trim();
    return result('approval', 'edit approval note',
      `Note saved on approval #${approval.id}: ${approval.note}. It is still pending your yes.`);
  }

  m = text.match(/^remind me (tomorrow|today) to (.+)$/i);
  if (m) {
    const due = new Date(today.getTime()
      + (m[1].toLowerCase() === 'tomorrow' ? dayMs : 0));
    const title = m[2].trim();
    state.counters.reminder += 1;
    state.reminders.push({
      id: state.counters.reminder, title, due: isoDay(due), done: false,
    });
    return result('reminder', 'add reminder',
      `Reminder set for ${isoDay(due)}: ${title}.`,
      state.reminders.some((r) => r.title === title && !r.done));
  }
  if (low === 'reminders') {
    const open = state.reminders.filter((r) => !r.done);
    if (!open.length) return result('reminder', 'list reminders', 'No open reminders.');
    return result('reminder', 'list reminders',
      open.map((r) => `#${r.id} ${r.due} ${r.title}`).join('\n'));
  }

  m = text.match(/^follow up on (.+)$/i);
  if (m) {
    const title = m[1].trim();
    state.counters.followUp += 1;
    state.followUps.push({
      id: state.counters.followUp, title, done: false, createdAt: now.toISOString(),
    });
    return result('followup', 'add follow up',
      `Follow up saved: ${title}. It stays open until you resolve it.`,
      state.followUps.some((f) => f.title === title && !f.done));
  }
  if (low === 'follow ups' || low === 'followups') {
    const open = state.followUps.filter((f) => !f.done);
    if (!open.length) return result('followup', 'list follow ups', 'No open follow ups.');
    return result('followup', 'list follow ups',
      open.map((f) => `#${f.id} ${f.title}`).join('\n'));
  }
  m = low.match(/^resolve follow up (\d+)$/);
  if (m) {
    const item = state.followUps.find((f) => f.id === parseInt(m[1], 10));
    if (!item) return result('followup', 'find follow up', 'No follow up with that number.', false);
    item.done = true;
    return result('followup', 'resolve follow up', `Resolved: ${item.title}.`, item.done);
  }

  if (low === 'briefing' || low === 'daily briefing') {
    return result('briefing', 'daily health briefing', briefing(state, now));
  }

  if (options.geminiAnswer) {
    return result('gemini', 'ask Gemini', options.geminiAnswer, true, 'live');
  }
  return result('demo', 'offline demo fallback',
    'Offline demo mode: no working Gemini key, so I cannot answer general questions, and I never diagnose or give medical advice in any mode. Every local tracking tool still works. Type help to see them, or add your Gemini key for live answers. For medical concerns, see a clinician.',
    false);
}

module.exports = { blankState, handle, briefing, weeklyReport };
