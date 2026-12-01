import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

<<<<<<< HEAD

# Placeholder data for the first release. These will be replaced by verified
# facility records from the database once the local directory is curated.
PLACEHOLDER_CHECKUPS = [
    {
        "name": "City Health Office Wellness Clinic",
        "category": "General health",
        "address": "City Health Office, Downtown",
        "availability": "Walk-ins accepted · Mon–Fri",
        "details": "Basic consultations, blood pressure checks, and referrals.",
        "tag": "Free",
    },
    {
        "name": "Community Dental Care Day",
        "category": "Dental care",
        "address": "Barangay Community Center",
        "availability": "Every Wednesday · 9 AM–3 PM",
        "details": "Dental screening and simple oral-health consultations.",
        "tag": "Free",
    },
    {
        "name": "Student Mental Health Support Desk",
        "category": "Mental health",
        "address": "Campus Student Services Building",
        "availability": "Appointment recommended · Weekdays",
        "details": "Private wellbeing consultations and support referrals.",
        "tag": "Free",
    },
    {
        "name": "Community Skin & Wellness Clinic",
        "category": "Skin care",
        "address": "District Health Center",
        "availability": "Tuesday & Thursday · 8 AM–12 PM",
        "details": "Skin checks, health education, and referral support.",
        "tag": "Free",
    },
]


def search_checkups(request):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    results = PLACEHOLDER_CHECKUPS

    if query:
        query_lower = query.lower()
        results = [item for item in results if query_lower in " ".join(item.values()).lower()]
    if category:
        results = [item for item in results if item["category"] == category]

    categories = sorted({item["category"] for item in PLACEHOLDER_CHECKUPS})
    return render(request, "facilities/search.html", {
        "results": results,
        "categories": categories,
        "query": query,
        "selected_category": category,
    })

# Create your views here.
=======
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.core.models import HealthCategory

from .models import Appointment, Facility

DAY_NUMBERS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
CLINIC_TIMEZONE = ZoneInfo("Asia/Manila")


def facility_schedule(facility):
    """Read the existing display format, e.g. 'Mon-Fri, 8:00 AM - 5:00 PM'."""
    match = re.search(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:\s*-\s*(Mon|Tue|Wed|Thu|Fri|Sat|Sun))?\s*,\s*(\d{1,2}:\d{2}\s*[AP]M)\s*-\s*(\d{1,2}:\d{2}\s*[AP]M)", facility.hours, re.I)
    if not match:
        return set(), None, None
    first, last, opening, closing = match.groups()
    first = next(k for k in DAY_NUMBERS if k.lower() == first.lower())
    last = next((k for k in DAY_NUMBERS if k.lower() == last.lower()), first)
    start_day, end_day = DAY_NUMBERS[first], DAY_NUMBERS[last]
    days = {(start_day + offset) % 7 for offset in range((end_day - start_day) % 7 + 1)}
    return days, datetime.strptime(opening.upper(), "%I:%M %p").time(), datetime.strptime(closing.upper(), "%I:%M %p").time()


def available_slots(facility, start_date=None, days_ahead=21):
    open_days, opening, closing = facility_schedule(facility)
    if not open_days or not opening or not closing:
        return {}
    now = datetime.now(CLINIC_TIMEZONE)
    start_date = start_date or now.date()
    occupied = set(Appointment.objects.filter(
        facility=facility, appointment_date__gte=start_date,
        appointment_date__lte=start_date + timedelta(days=days_ahead),
    ).values_list("appointment_date", "appointment_time"))
    slots = {}
    for offset in range(days_ahead + 1):
        slot_date = start_date + timedelta(days=offset)
        if slot_date.weekday() not in open_days:
            continue
        current = datetime.combine(slot_date, opening)
        end = datetime.combine(slot_date, closing)
        day_slots = []
        while current + timedelta(minutes=30) <= end:
            slot_time = current.time()
            is_future = slot_date > now.date() or slot_time > now.time().replace(tzinfo=None)
            if is_future and (slot_date, slot_time) not in occupied:
                day_slots.append((slot_time, current.strftime("%I:%M %p").lstrip("0")))
            current += timedelta(minutes=30)
        if day_slots:
            slots[slot_date] = day_slots
    return slots


def facility_list(request):
    """Free-checkup establishments, filterable by search text and checkup type."""
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()

    facilities = Facility.objects.filter(is_open=True, is_free=True).prefetch_related("categories")
    if query:
        facilities = facilities.filter(
            Q(name__icontains=query) | Q(address__icontains=query) | Q(city__icontains=query)
        )
    if category_id.isdigit():
        facilities = facilities.filter(categories__id=int(category_id))

    return render(request, "facilities/list.html", {
        "facilities": facilities.distinct().order_by("name"),
        "categories": HealthCategory.objects.order_by("name"),
        "query": query,
        "selected_category": int(category_id) if category_id.isdigit() else None,
    })


@login_required
def appointment_book(request):
    facilities = Facility.objects.filter(is_open=True, is_free=True).prefetch_related("categories").order_by("name")
    facility_id = request.POST.get("facility") or request.GET.get("facility", "")
    facility = facilities.filter(pk=facility_id).first() if str(facility_id).isdigit() else None
    slots_by_day = available_slots(facility) if facility else {}
    if request.method == "POST":
        day_raw = request.POST.get("day", "")
        time_raw = request.POST.get("time", "")
        try:
            chosen_day = date.fromisoformat(day_raw)
            chosen_time = time.fromisoformat(time_raw)
        except ValueError:
            chosen_day = chosen_time = None
        valid_slots = dict((d, [t for t, _ in choices]) for d, choices in slots_by_day.items())
        if facility and chosen_day in valid_slots and chosen_time in valid_slots[chosen_day]:
            try:
                with transaction.atomic():
                    Appointment.objects.create(user=request.user, facility=facility,
                                               appointment_date=chosen_day, appointment_time=chosen_time)
            except IntegrityError:
                messages.error(request, "That time was just booked. Please choose another available slot.")
            else:
                messages.success(request, "Your appointment request is booked.")
                return redirect("appointment_book")
        else:
            messages.error(request, "Choose a clinic and an available day and time.")
    days = [{"value": day.isoformat(), "label": day.strftime("%A, %B %d").replace(" 0", " "),
             "times": [{"value": slot.isoformat(), "label": label} for slot, label in times]}
            for day, times in slots_by_day.items()]
    return render(request, "facilities/appointments.html", {
        "facilities": facilities, "selected_facility": facility, "days": days,
        "appointments": request.user.appointments.select_related("facility").filter(appointment_date__gte=datetime.now(CLINIC_TIMEZONE).date()),
    })
>>>>>>> 07840318fa1b365a6d7e587f5fc4ebed1f36239d
