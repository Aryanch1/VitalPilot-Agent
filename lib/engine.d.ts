export interface VitalApproval {
  id: number; kind: string; title: string; risk: string;
  consequence: string; status: string; createdAt: string;
  snoozedUntil: string | null; note: string;
}
export interface VitalHabit {
  id: number; name: string; frequency: string; targetPerWeek: number;
}
export interface VitalCheckIn { id: number; habitId: number; date: string }
export interface VitalWaterLog { id: number; date: string; glasses: number }
export interface VitalSleepLog { id: number; date: string; hours: number }
export interface VitalStepsLog { id: number; date: string; steps: number }
export interface VitalWorkoutLog {
  id: number; date: string; type: string; minutes: number;
}
export interface VitalMoodLog {
  id: number; date: string; mood: number; energy: number;
}
export interface VitalReminder { id: number; title: string; due: string; done: boolean }
export interface VitalFollowUp { id: number; title: string; done: boolean; createdAt: string }
export interface VitalState {
  preferences: Record<string, string>;
  habits: VitalHabit[];
  checkIns: VitalCheckIn[];
  water: VitalWaterLog[];
  sleep: VitalSleepLog[];
  steps: VitalStepsLog[];
  workouts: VitalWorkoutLog[];
  mood: VitalMoodLog[];
  approvals: VitalApproval[];
  reminders: VitalReminder[];
  followUps: VitalFollowUp[];
  counters: { habit: number; checkIn: number; log: number; approval: number; reminder: number; followUp: number };
}
export interface VitalResult {
  state: VitalState; tool: string; plan: string; reply: string;
  verified: boolean; mode: string;
}
export function blankState(): VitalState;
export function handle(
  state: VitalState,
  command: string,
  options?: { now?: Date | string; geminiAnswer?: string; mode?: string }
): VitalResult;
export function briefing(state: VitalState, now: Date): string;
export function weeklyReport(state: VitalState, today: Date): string;
