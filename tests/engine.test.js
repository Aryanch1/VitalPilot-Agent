// VitalPilot engine tests. Author: Aryanmouli Cherupalli.
const test = require('node:test');
const assert = require('node:assert');
const { blankState, handle } = require('../lib/engine');

// 2027-03-03 is a Wednesday; that week runs Mon 2027-03-01 to Sun 2027-03-07.
const NOW = new Date('2027-03-03T09:00:00Z');
const run = (state, command, now = NOW) => handle(state, command, { now });
const withHabits = () => {
  const state = blankState();
  run(state, 'add habit morning stretch daily');
  run(state, 'add habit gym 3 times a week');
  return state;
};

test('habits added with targets', () => {
  const state = withHabits();
  assert.strictEqual(state.habits.length, 2);
  assert.strictEqual(state.habits[1].targetPerWeek, 3);
});

test('duplicate habit refused', () => {
  const state = withHabits();
  assert.ok(run(state, 'add habit gym daily').reply.includes('already exists'));
  assert.strictEqual(state.habits.length, 2);
});

test('check in duplicate same day not double counted', () => {
  const state = withHabits();
  run(state, 'done gym');
  assert.ok(run(state, 'check in gym').reply.includes('already checked in today'));
  assert.strictEqual(state.checkIns.length, 1);
});

test('streak counts consecutive days', () => {
  const state = withHabits();
  for (const daysAgo of [2, 1, 0]) {
    run(state, 'done morning stretch',
      new Date(NOW.getTime() - daysAgo * 86400000));
  }
  assert.ok(run(state, 'streak morning stretch').reply.includes('streak: 3'));
});

test('habit progress this week', () => {
  const state = withHabits();
  run(state, 'done gym');
  assert.ok(run(state, 'habit progress').reply.includes('gym: 1 of 3'));
});

test('water glasses, ml and remembered goal', () => {
  const state = blankState();
  run(state, 'remember my water goal is 10');
  assert.ok(run(state, 'log water 500 ml').reply.includes('2 of 10'));
  assert.ok(run(state, 'water today').reply.includes('8 to go'));
});

test('negative water refused', () => {
  const state = blankState();
  assert.strictEqual(run(state, 'log water -2 glasses').verified, false);
  assert.strictEqual(state.water.length, 0);
});

test('sleep average and over 24 refused', () => {
  const state = blankState();
  assert.ok(run(state, 'sleep average').reply.includes('No sleep logged yet'));
  run(state, 'log sleep 7.5 hours');
  assert.ok(run(state, 'sleep average').reply.includes('7.5 hours'));
  assert.strictEqual(run(state, 'log sleep 30 hours').verified, false);
});

test('steps today and week vs goal', () => {
  const state = blankState();
  run(state, 'log steps 6500');
  assert.ok(run(state, 'steps today').reply.includes('6,500 of 8,000'));
  assert.ok(run(state, 'steps this week').reply.includes('Steps this week: 6,500'));
});

test('workouts week total', () => {
  const state = blankState();
  run(state, 'log workout run 30 minutes');
  assert.ok(run(state, 'log workout yoga 20 minutes').reply
    .includes('2 session(s), 50 minutes'));
});

test('mood validation and trend', () => {
  const state = blankState();
  assert.strictEqual(run(state, 'log mood 11 energy 5').verified, false);
  run(state, 'log mood 7 energy 6');
  assert.ok(run(state, 'mood trend').reply.includes('mood average 7 of 10'));
});

test('weekly report honest gaps and disclaimer', () => {
  const state = withHabits();
  run(state, 'done gym');
  const reply = run(state, 'weekly report').reply;
  assert.ok(reply.includes('Habit gym: 1 of 3'));
  assert.ok(reply.includes('No sleep logged this week.'));
  assert.ok(reply.includes('not medical advice'));
});

test('plan my week spread', () => {
  const reply = run(withHabits(), 'plan my week').reply;
  assert.ok(reply.includes('Monday: morning stretch, gym'));
  assert.ok(reply.includes('Friday: morning stretch, gym'));
});

test('delete all habits needs approval', () => {
  const state = withHabits();
  run(state, 'delete all habits');
  assert.strictEqual(state.habits.length, 2);
  run(state, 'approve 1');
  assert.strictEqual(state.habits.length, 0);
});

test('approval expiry, snooze and edit', () => {
  const state = withHabits();
  run(state, 'delete all logs');
  run(state, 'log water 1 glass');
  run(state, 'delete all logs');
  assert.ok(run(state, 'snooze approval 1').reply.includes('Snoozed'));
  assert.ok(run(state, 'edit approval 1 wait').reply.includes('Note saved'));
  const later = new Date(NOW.getTime() + 49 * 3600000);
  assert.strictEqual(run(state, 'approve 1', later).verified, false);
  assert.strictEqual(state.approvals[0].status, 'expired');
});

test('memory, reminders, follow ups, briefing', () => {
  const state = withHabits();
  run(state, 'remember wake time is 6 am');
  run(state, 'remind me tomorrow to stretch');
  run(state, 'follow up on new running shoes');
  const reply = run(state, 'briefing').reply;
  assert.ok(reply.includes('Habits checked in today: 0 of 2'));
  assert.ok(reply.includes('new running shoes'));
  run(state, 'cancel reminder 1');
  assert.ok(run(state, 'reminders').reply.includes('No open reminders'));
  run(state, 'resolve follow up 1');
  assert.ok(run(state, 'follow ups').reply.includes('No open follow ups'));
});

test('demo mode honest', () => {
  const result = run(blankState(), 'why does my knee hurt');
  assert.strictEqual(result.tool, 'demo');
  assert.strictEqual(result.verified, false);
  assert.ok(result.reply.includes('see a clinician'));
});
