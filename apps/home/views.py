from datetime import datetime
from zoneinfo import ZoneInfo

from django.shortcuts import render

from apps.user_settings.reminders import home_reminders


def home(request):
    appointments, reminders = [], []
    if request.user.is_authenticated:
        reminders = home_reminders(request.user)
        appointments = request.user.appointments.select_related("facility").filter(
            appointment_date__gte=datetime.now(ZoneInfo("Asia/Manila")).date()
        )[:3]
    return render(request, "home/home.html", {"upcoming_appointments": appointments, "reminders": reminders})
