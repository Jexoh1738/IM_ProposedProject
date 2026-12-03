from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.shortcuts import render

from apps.user_settings.reminders import home_reminders

from .helplines import EMERGENCY, HELPLINES, LAST_VERIFIED


def home(request):
    appointments, reminders = [], []
    if request.user.is_authenticated:
        reminders = home_reminders(request.user)
        appointments = request.user.appointments.select_related("facility").filter(
            appointment_date__gte=datetime.now(ZoneInfo("Asia/Manila")).date()
        )[:3]
    return render(request, "home/home.html", {"upcoming_appointments": appointments, "reminders": reminders})


def help_now(request):
    """Emergency and crisis contacts. Public on purpose: someone in distress must not need to log in."""
    return render(request, "help/help.html", {
        "emergency": EMERGENCY, "helplines": HELPLINES, "last_verified": LAST_VERIFIED,
    })


def privacy(request):
    return render(request, "legal/privacy.html", {
        "updated": "2 December 2026", "contact_email": settings.PRIVACY_CONTACT_EMAIL,
    })


def terms(request):
    return render(request, "legal/terms.html", {
        "updated": "2 December 2026", "contact_email": settings.PRIVACY_CONTACT_EMAIL,
    })
