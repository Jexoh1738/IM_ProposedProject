from datetime import datetime
from zoneinfo import ZoneInfo

from django.shortcuts import render


def home(request):
    appointments = []
    if request.user.is_authenticated:
        appointments = request.user.appointments.select_related("facility").filter(
            appointment_date__gte=datetime.now(ZoneInfo("Asia/Manila")).date()
        )[:3]
    return render(request, "home/home.html", {"upcoming_appointments": appointments})
