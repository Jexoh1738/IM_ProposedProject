"""Everything Wellspace stores about one person, as plain data (for 'Download my data')."""
from django.utils import timezone

from apps.surveys.models import SurveyResponse

from .models import UserPreference


def _day(value):
    return value.isoformat() if value else None


def export_user_data(user):
    """A JSON-friendly dict of the user's own data. The password (even hashed) is deliberately left out."""
    prefs = UserPreference.objects.filter(user=user).first()

    check_ins = []
    responses = (SurveyResponse.objects.filter(user=user).select_related("survey")
                 .prefetch_related("answers__question").order_by("week_start"))
    for r in responses:
        check_ins.append({
            "survey": r.survey.title,
            "week_start": _day(r.week_start),
            "submitted_at": _day(r.submitted_at),
            "answers": [{"question": a.question.text, "answer": a.value}
                        for a in sorted(r.answers.all(), key=lambda a: a.question_id)],
        })

    return {
        "exported_at": timezone.now().isoformat(),
        "account": {
            "first_name": user.first_name, "last_name": user.last_name, "email": user.email,
            "joined": _day(user.date_joined), "last_login": _day(user.last_login),
        },
        "preferences": None if prefs is None else {
            "weekly_reminder": prefs.weekly_reminder,
            "reminder_day": prefs.get_reminder_day_display(),
            "appointment_reminders": prefs.appointment_reminders,
            "privacy_notice_accepted_at": _day(prefs.privacy_consent_at),
        },
        "check_ins": check_ins,
        "appointments": [{
            "clinic": a.facility.name, "address": f"{a.facility.address}, {a.facility.city}",
            "date": _day(a.appointment_date), "time": a.appointment_time.strftime("%H:%M"),
            "checkup_type": a.category.name if a.category else None,
            "outcome": a.get_outcome_display() if a.outcome else "Not answered yet",
            "booked_at": _day(a.created_at),
        } for a in user.appointments.select_related("facility", "category")],
        "saved_places": [{"clinic": s.facility.name, "saved_at": _day(s.created_at)}
                         for s in user.saved_facilities.select_related("facility")],
        "visits": [{"clinic": v.facility.name, "checkup_type": v.category.name, "date": _day(v.visited_at),
                    "how_it_went": v.get_experience_display() if v.experience else None}
                   for v in user.visits.select_related("facility", "category")],
    }
