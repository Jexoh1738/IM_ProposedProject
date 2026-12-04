from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.user_settings.reminders import home_reminders

from .helplines import EMERGENCY, HELPLINES, LAST_VERIFIED
from .recommendations import hide_for_a_week, recommend_for


def home(request):
    appointments, reminders, recommendation = [], [], None
    if request.user.is_authenticated:
        reminders = home_reminders(request.user)
        recommendation = recommend_for(request.user, request.session)
        appointments = request.user.appointments.select_related("facility").filter(
            appointment_date__gte=datetime.now(ZoneInfo("Asia/Manila")).date()
        )[:3]
    return render(request, "home/home.html", {
        "upcoming_appointments": appointments, "reminders": reminders, "recommendation": recommendation,
    })


@login_required
@require_POST
def dismiss_recommendation(request):
    """'Not now': hide the suggestion for a week (remembered in the session only, nothing is stored)."""
    hide_for_a_week(request.session)
    return redirect("home")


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
