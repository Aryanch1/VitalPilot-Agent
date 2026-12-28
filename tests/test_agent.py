"""VitalPilot tests. Author: Aryanmouli Cherupalli."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
from agent import blank_state, handle  # noqa: E402

# 2027-03-03 is a Wednesday; that week runs Mon 2027-03-01 to Sun 2027-03-07.
NOW = datetime(2027, 3, 3, 9, 0, tzinfo=timezone.utc)


def run(state, command, now=NOW):
    return handle(state, command, now=now)


def with_habits():
    state = blank_state()
    run(state, "add habit morning stretch daily")
    run(state, "add habit gym 3 times a week")
    return state


def test_help_has_disclaimer():
    reply = run(blank_state(), "help")["reply"]
    assert "add habit morning stretch daily" in reply
    assert "not medical advice" in reply and "clinician" in reply


def test_add_habit_daily_and_weekly():
    state = with_habits()
    assert len(state["habits"]) == 2
    assert state["habits"][1]["targetPerWeek"] == 3


def test_add_habit_weekdays_target_five():
    state = blank_state()
    reply = run(state, "add habit vitamins weekdays")["reply"]
    assert "target 5" in reply


def test_duplicate_habit_refused():
    state = with_habits()
    reply = run(state, "add habit gym 2 times a week")["reply"]
    assert "already exists" in reply and len(state["habits"]) == 2


def test_weekly_target_out_of_range_refused():
    state = blank_state()
    result = run(state, "add habit gym 9 times a week")
    assert not result["verified"] and state["habits"] == []


def test_check_in_and_same_day_duplicate_not_double_counted():
    state = with_habits()
    assert "Checked in: gym" in run(state, "done gym")["reply"]
    reply = run(state, "check in gym")["reply"]
    assert "already checked in today" in reply
    assert len(state["checkIns"]) == 1


def test_check_in_unknown_habit_refused():
    result = run(with_habits(), "done swimming")
    assert not result["verified"]


def test_streak_counts_consecutive_days():
    state = with_habits()
    for days_ago in (2, 1, 0):
        run(state, "done morning stretch", now=NOW - timedelta(days=days_ago))
    assert "streak: 3 day(s)" in run(state, "streak morning stretch")["reply"]


def test_habit_progress_this_week():
    state = with_habits()
    run(state, "done gym")
    reply = run(state, "habit progress")["reply"]
    assert "gym: 1 of 3" in reply and "morning stretch: 0 of 7" in reply


def test_list_habits():
    reply = run(with_habits(), "habits")["reply"]
    assert "morning stretch (daily)" in reply
    assert "gym (3 times a week)" in reply


def test_delete_habit_direct_verified():
    state = with_habits()
    run(state, "done gym")
    reply = run(state, "delete habit gym")["reply"]
    assert "verified gone" in reply
    assert len(state["habits"]) == 1 and state["checkIns"] == []


def test_water_glasses_and_goal():
    state = blank_state()
    run(state, "remember my water goal is 10")
    reply = run(state, "log water 2 glasses")["reply"]
    assert "Today: 2 of 10 glasses goal" in reply
    assert "8 to go" in run(state, "water today")["reply"]


def test_water_ml_conversion():
    reply = run(blank_state(), "log water 500 ml")["reply"]
    assert "Logged 2 glasses" in reply and "500 ml" in reply


def test_water_default_goal_and_negative_refused():
    state = blank_state()
    assert "Goal: 8 glasses" in run(state, "water today")["reply"]
    result = run(state, "log water -2 glasses")
    assert not result["verified"] and state["water"] == []


def test_sleep_log_average_and_honest_empty():
    state = blank_state()
    assert "No sleep logged yet" in run(state, "sleep average")["reply"]
    run(state, "log sleep 7 hours", now=NOW - timedelta(days=1))
    run(state, "log sleep 8 hours")
    assert "average across the last 2" in run(state, "sleep average")["reply"]
    assert "7.5 hours" in run(state, "sleep average")["reply"]


def test_sleep_over_24_refused():
    state = blank_state()
    result = run(state, "log sleep 30 hours")
    assert not result["verified"] and state["sleep"] == []


def test_steps_today_week_and_goal():
    state = blank_state()
    run(state, "remember my step goal is 10000")
    reply = run(state, "log steps 6500")["reply"]
    assert "6,500 of 10,000" in reply
    assert "3,500 to go" in run(state, "steps today")["reply"]
    assert "Steps this week: 6,500" in run(state, "steps this week")["reply"]


def test_steps_negative_refused():
    result = run(blank_state(), "log steps -100")
    assert not result["verified"]


def test_workout_log_and_week_total():
    state = blank_state()
    run(state, "log workout run 30 minutes")
    reply = run(state, "log workout yoga 20 minutes")["reply"]
    assert "2 session(s), 50 minutes total" in reply
    assert "run: 30 minutes" in run(state, "workouts this week")["reply"]


def test_mood_log_trend_and_validation():
    state = blank_state()
    run(state, "log mood 7 energy 6")
    run(state, "log mood 9 energy 8")
    reply = run(state, "mood trend")["reply"]
    assert "mood average 8 of 10" in reply
    result = run(state, "log mood 11 energy 5")
    assert not result["verified"] and len(state["mood"]) == 2
    result = run(state, "log mood 0 energy 5")
    assert not result["verified"]


def test_weekly_report_from_logs_with_honest_gaps():
    state = with_habits()
    run(state, "done gym")
    run(state, "log water 3 glasses")
    reply = run(state, "weekly report")["reply"]
    assert "Habit gym: 1 of 3" in reply
    assert "Water: 3 glasses" in reply
    assert "No sleep logged this week." in reply
    assert "No mood logged this week." in reply
    assert "not medical advice" in reply


def test_plan_my_week_spread():
    state = with_habits()
    reply = run(state, "plan my week")["reply"]
    assert "Monday: morning stretch, gym" in reply
    assert "Wednesday: morning stretch, gym" in reply
    assert "Tuesday: morning stretch\n" in reply


def test_memory_round_trip():
    state = blank_state()
    run(state, "remember wake time is 6 am")
    assert "wake time: 6 am" in run(state, "what do you remember")["reply"]


def test_delete_all_habits_needs_approval_then_works():
    state = with_habits()
    run(state, "delete all habits")
    assert len(state["habits"]) == 2
    reply = run(state, "approve 1")["reply"]
    assert "verified empty" in reply and state["habits"] == []


def test_delete_all_logs_approval_keeps_habits():
    state = with_habits()
    run(state, "log water 2 glasses")
    run(state, "delete all logs")
    assert len(state["water"]) == 1
    run(state, "approve 1")
    assert state["water"] == [] and len(state["habits"]) == 2


def test_clear_memory_gated_and_reject_keeps():
    state = blank_state()
    run(state, "remember wake time is 6 am")
    run(state, "forget everything")
    run(state, "reject 1")
    assert state["preferences"] != {}


def test_approval_snooze_and_edit():
    state = with_habits()
    run(state, "delete all habits")
    assert "Snoozed" in run(state, "snooze approval 1")["reply"]
    assert "Note saved" in run(state, "edit approval 1 check first")["reply"]
    assert len(state["habits"]) == 2


def test_approval_expiry_after_48_hours():
    state = with_habits()
    run(state, "delete all habits")
    later = NOW + timedelta(hours=49)
    result = run(state, "approve 1", now=later)
    assert not result["verified"]
    assert state["approvals"][0]["status"] == "expired"
    assert len(state["habits"]) == 2


def test_reminder_lifecycle_and_cancel():
    state = blank_state()
    run(state, "remind me tomorrow to stretch")
    assert state["reminders"][0]["due"] == "2027-03-04"
    run(state, "remind me today to drink water")
    assert "Cancelled" in run(state, "cancel reminder 2")["reply"]
    assert "Done" in run(state, "done reminder 1")["reply"]
    assert "No open reminders" in run(state, "reminders")["reply"]


def test_follow_up_lifecycle():
    state = blank_state()
    run(state, "follow up on new running shoes")
    assert "new running shoes" in run(state, "follow ups")["reply"]
    run(state, "resolve follow up 1")
    assert "No open follow ups" in run(state, "follow ups")["reply"]


def test_briefing():
    state = with_habits()
    run(state, "done gym")
    reply = run(state, "briefing")["reply"]
    assert "Habits checked in today: 1 of 2" in reply
    assert "Still open today: morning stretch" in reply
    assert "Water today: 0 of 8" in reply


def test_demo_mode_honest_no_medical_advice():
    os.environ.pop("GEMINI_API_KEY", None)
    result = run(blank_state(), "why does my knee hurt")
    assert result["tool"] == "demo" and not result["verified"]
    assert "Offline demo mode" in result["reply"]
    assert "see a clinician" in result["reply"]


def test_gemini_text_used():
    result = handle(blank_state(), "any tips", now=NOW,
                    gemini_text="Keep a steady routine.")
    assert result["mode"] == "live"
    assert result["reply"] == "Keep a steady routine."
