"""Turns a user's saved preferences (Settings > Preferences) into reminders on their home screen."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.urls import reverse

from apps.surveys.models import SurveyResponse
from apps.surveys.views import week_start

from .models import UserPreference

CLINIC_TIMEZONE = ZoneInfo("Asia/Manila")


def home_reminders(user, now=None):
    """
    Reminders to show on the user's home screen, as a list of {"text", "url", "action", "icon"}.

    * Weekly check-in: from the user's chosen weekday, until they have checked in that week.
    * Appointments:    one that starts later today or tomorrow.
    A reminder type the user switched off never appears.
    """
    now = now or datetime.now(CLINIC_TIMEZONE)
    today = now.date()
    prefs, _ = UserPreference.objects.get_or_create(user=user)
    reminders = []

    if prefs.weekly_reminder and today.weekday() >= prefs.reminder_day:
        if not SurveyResponse.objects.filter(user=user, week_start=week_start(today)).exists():
            day_name = UserPreference.Weekday(prefs.reminder_day).label
            if today.weekday() == prefs.reminder_day:
                text = f"It's {day_name}. Time for your weekly check-in."
            else:
                text = "You haven't done this week's check-in yet."
            reminders.append({"text": text, "icon": "\u2661", "action": "Start check-in",
                              "url": reverse("survey_take", args=[1])})

    if prefs.appointment_reminders:
        soonest = None
        window_end = today + timedelta(days=1)
        for appt in user.appointments.select_related("facility").filter(
                appointment_date__gte=today, appointment_date__lte=window_end):
            starts = datetime.combine(appt.appointment_date, appt.appointment_time).replace(tzinfo=now.tzinfo)
            if starts >= now:
                soonest = appt
                break  # appointments are ordered by date, then time
        if soonest:
            when = "today" if soonest.appointment_date == today else "tomorrow"
            reminders.append({
                "text": f"Reminder: you have an appointment {when} at "
                        f"{soonest.appointment_time.strftime('%I:%M %p').lstrip('0')}, {soonest.facility.name}.",
                "icon": "\u25a6", "action": "View appointments", "url": reverse("appointment_book"),
            })

        # Follow-up: an appointment from the last two weeks that the person has not answered yet.
        waiting = user.appointments.select_related("facility").filter(
            outcome="", appointment_date__lt=today, appointment_date__gte=today - timedelta(days=14),
        ).order_by("-appointment_date", "-appointment_time").first()
        if waiting:
            reminders.append({
                "text": f"How was your appointment at {waiting.facility.name} on "
                        f"{waiting.appointment_date:%B} {waiting.appointment_date.day}? Let us know if you went.",
                "icon": "\u2713", "action": "Answer", "url": reverse("appointment_list") + "#past",
            })
    return reminders
