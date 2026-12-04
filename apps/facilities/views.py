
from datetime import date, datetime, time, timedelta
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from zoneinfo import ZoneInfo
from apps.core.models import HealthCategory

from .models import Appointment, CheckupVisit, Facility, SavedFacility

CLINIC_TIMEZONE = ZoneInfo("Asia/Manila")
SLOT_MINUTES = 30
FULL_DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
HOURS_EXAMPLE = "Mon-Fri, 8:00 AM - 5:00 PM"

_DASH = r"(?:-|\u2013|\u2014|to)"
_TIME = r"(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?"
_WINDOW_RE = re.compile(_TIME + r"\s*" + _DASH + r"\s*" + _TIME, re.I)
_RANGE_RE = re.compile(r"^([a-z]+)\.?\s*" + _DASH + r"\s*([a-z]+)\.?$", re.I)


def _day_index(word):
    """'Mon' / 'tues' / 'Thursday' -> 0-6, or None if it is not a day name."""
    word = word.lower().rstrip(".")
    if len(word) < 3:
       return None
    return next((i for i, name in enumerate(FULL_DAY_NAMES) if name.startswith(word)), None)


def _to_time(hour, minute, meridiem):
   hour = int(hour) % 12 + (12 if meridiem.lower() == "p" else 0)
   return time(hour, int(minute or 0))


def parse_hours(text):
    """
    Read a clinic's display hours into (open_weekdays, windows).

    Understands, for example:
        'Mon-Fri, 8:00 AM - 5:00 PM'          'Sat, 9:00 AM - 12:00 PM'
        'Mon, Wed, Fri, 9:00 AM - 3:00 PM'    'Daily, 8 AM - 5 PM'
        'Mon-Fri, 8:00 AM - 12:00 PM, 1:00 PM - 5:00 PM'   (two windows = lunch break)
    Returns (set(), []) when the text cannot be understood, so callers never crash.
    """
    text = (text or "").strip()
    windows = [(_to_time(*m.group(1, 2, 3)), _to_time(*m.group(4, 5, 6))) for m in _WINDOW_RE.finditer(text)]
    windows = [(a, b) for a, b in windows if a < b]
    first_window = _WINDOW_RE.search(text)
    day_part = text[: first_window.start()] if first_window else text

    days = set()
    if re.search(r"\b(daily|every\s*day|7\s*days)\b", day_part, re.I):
        days = set(range(7))
    else:
        for piece in re.split(r"[,&/]|\band\b", day_part, flags=re.I):
            piece = piece.strip()
            if not piece:
                continue
            ranged = _RANGE_RE.match(piece)
            if ranged and _day_index(ranged.group(1)) is not None and _day_index(ranged.group(2)) is not None:
                start, stop = _day_index(ranged.group(1)), _day_index(ranged.group(2))
                days |= {(start + offset) % 7 for offset in range((stop - start) % 7 + 1)}
            elif _day_index(piece) is not None:
                days.add(_day_index(piece))
    return (days, windows) if days and windows else (set(), [])


def facility_schedule(facility):
    """(open_weekdays, windows) for a facility, from its display hours."""
    return parse_hours(facility.hours)


def available_slots(facility, start_date=None, days_ahead=21):
    """{date: [(time, label), ...]} of free 30-minute slots, from the clinic's hours."""
    open_days, windows = facility_schedule(facility)
    if not open_days or not windows:
        return {}
    now = datetime.now(CLINIC_TIMEZONE)
    start_date = start_date or now.date()
    occupied = set(Appointment.objects.filter(
        facility=facility, appointment_date__gte=start_date,
        appointment_date__lte=start_date + timedelta(days=days_ahead),
    ).values_list("appointment_date", "appointment_time"))
    step = timedelta(minutes=SLOT_MINUTES)
    slots = {}
    for offset in range(days_ahead + 1):
        slot_date = start_date + timedelta(days=offset)
        if slot_date.weekday() not in open_days:
            continue
        day_slots = {}
        for opening, closing in windows:
            current, end = datetime.combine(slot_date, opening), datetime.combine(slot_date, closing)
            while current + step <= end:
                slot_time = current.time()
                is_future = slot_date > now.date() or slot_time > now.time().replace(tzinfo=None)
                if is_future and (slot_date, slot_time) not in occupied:
                    day_slots[slot_time] = current.strftime("%I:%M %p").lstrip("0")

                current += step
        if day_slots:
            slots[slot_date] = sorted(day_slots.items())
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

    saved_ids = set(request.user.saved_facilities.values_list("facility_id", flat=True)) if request.user.is_authenticated else set()
    return render(request, "facilities/list.html", {
        "saved_ids": saved_ids,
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
            if Appointment.objects.filter(user=request.user, appointment_date=chosen_day,
                                          appointment_time=chosen_time).exists():
                messages.error(request, "You already have an appointment at that time. Please choose another time.")
                return redirect(f"{reverse('appointment_book')}?facility={facility.pk}")
            category_id = request.POST.get("category", "")
            category = facility.categories.filter(pk=category_id).first() if category_id.isdigit() else None
            try:
                with transaction.atomic():
                    Appointment.objects.create(user=request.user, facility=facility, category=category,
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
    preselect = request.GET.get("category", "")
    return render(request, "facilities/appointments.html", {
        "facilities": facilities, "selected_facility": facility, "days": days,
        "preselect_category": int(preselect) if preselect.isdigit() else None,
        "appointments": request.user.appointments.select_related("facility").filter(appointment_date__gte=datetime.now(CLINIC_TIMEZONE).date()),
    })


def _upcoming_filter(now):
    """Appointments that have not started yet (later today counts as upcoming)."""
    return Q(appointment_date__gt=now.date()) | Q(appointment_date=now.date(), appointment_time__gte=now.time())


@login_required
def appointment_list(request):
    """The signed-in user's own appointments: upcoming (cancellable) and past."""
    now = datetime.now(CLINIC_TIMEZONE)
    mine = request.user.appointments.select_related("facility")
    upcoming = _upcoming_filter(now)
    mine = mine.select_related("category", "visit")
    past = list(mine.exclude(upcoming).order_by("-appointment_date", "-appointment_time")[:20])
    for a in past:
        # a clinic's own checkup types, or every type if the clinic lists none, for the follow-up form
        a.type_choices = list(a.facility.categories.all()) or list(HealthCategory.objects.order_by("name"))
    return render(request, "facilities/my_appointments.html", {
        "upcoming": mine.filter(upcoming).order_by("appointment_date", "appointment_time"),
        "past": past, "experiences": CheckupVisit.Experience.choices,
    })


@login_required
@require_POST
def appointment_cancel(request, appointment_id):
    """Cancel one of the user's own upcoming appointments. Deleting the row frees the slot for others."""
    now = datetime.now(CLINIC_TIMEZONE)
    appointment = get_object_or_404(
        request.user.appointments.filter(_upcoming_filter(now)), pk=appointment_id
    )
    name = appointment.facility.name
    appointment.delete()
    messages.success(request, f"Your appointment at {name} was cancelled.")
    return redirect("appointment_list")


@login_required
@require_POST
def appointment_outcome(request, appointment_id):
    """After an appointment has passed: record that the person went (and how it went) or could not make it."""
    now = datetime.now(CLINIC_TIMEZONE)
    appointment = get_object_or_404(
        request.user.appointments.select_related("facility", "category"), pk=appointment_id
    )
    back = redirect(f"{reverse('appointment_list')}#past")

    if (appointment.appointment_date, appointment.appointment_time) > (now.date(), now.time()):
        messages.error(request, "You can answer this once your appointment time has passed.")
        return back
    if appointment.outcome:
        messages.info(request, "You have already answered this one.")
        return back

    choice = request.POST.get("outcome")
    if choice == "missed":
        appointment.outcome = Appointment.Outcome.MISSED
        appointment.save(update_fields=["outcome"])
        messages.success(request, "Thanks for letting us know. You can book another time whenever you are ready.")
        return back
    if choice != "attended":
        messages.error(request, "Please choose whether you went.")
        return back

    allowed = list(appointment.facility.categories.all()) or list(HealthCategory.objects.all())
    category = next((c for c in allowed if str(c.pk) == request.POST.get("category", "")), None) or appointment.category
    if category is None:
        messages.error(request, "Please choose the type of checkup you had.")
        return back
    experience = request.POST.get("experience", "")
    if experience not in CheckupVisit.Experience.values:
        experience = ""
    with transaction.atomic():
        CheckupVisit.objects.create(
            user=request.user, facility=appointment.facility, category=category,
            visited_at=appointment.appointment_date, appointment=appointment, experience=experience,
        )
        appointment.outcome = Appointment.Outcome.ATTENDED
        appointment.category = category
        appointment.save(update_fields=["outcome", "category"])
    messages.success(request, "Thanks! Your visit has been saved. We'll link your next check-in to it.")
    return back


@login_required
@require_POST
def facility_save_toggle(request, facility_id):
    """Save a facility, or remove it from the user's saved places if it is already saved."""
    facility = get_object_or_404(Facility, pk=facility_id)
    removed, _ = SavedFacility.objects.filter(user=request.user, facility=facility).delete()
    if removed:
        messages.success(request, f"Removed {facility.name} from your saved places.")
    else:
        SavedFacility.objects.get_or_create(user=request.user, facility=facility)
        messages.success(request, f"Saved {facility.name}.")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("facility_list")
    return redirect(target)


@login_required
def saved_facilities(request):
    saved = request.user.saved_facilities.select_related("facility").prefetch_related("facility__categories")
    return render(request, "facilities/saved.html", {"saved": saved})

