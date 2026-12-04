"""
"Recommended for you": a gentle clinic suggestion based on the person's recent check-ins.

How it decides (all rules read only the 1-5 ratings and the yes/no pain answer, never the free-text note):
  * mental wellbeing : the latest check-in was very hard (mood 1 or stress 5), or the last two were both hard
                       (mood 2 or lower, or stress 4 or higher)
  * general checkup  : physical pain/discomfort reported in the latest check-in or in 2 of the last 3, or sleep
                       rated 2 or lower in two check-ins in a row
It only looks at check-ins from the last two weeks, never repeats itself while an appointment of that kind is
already booked, and can be dismissed for a week. It suggests; it never diagnoses.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.facilities.models import Appointment, Facility
from apps.facilities.views import CLINIC_TIMEZONE, available_slots
from apps.surveys.models import Question, SurveyResponse
from apps.surveys.progress import _describe

RECENT_DAYS = 14
HIDE_DAYS = 7
MAX_CLINICS = 3
SESSION_KEY = "recommendation_hidden_until"

# Words that identify a HealthCategory.kind (admins may spell the kind slightly differently).
KIND_WORDS = {"mental": ("mental",), "physical": ("physical", "general")}


@dataclass
class Signal:
    kind: str       # "mental" or "physical"
    title: str
    reason: str


@dataclass
class ClinicOption:
    facility: Facility
    category_id: int
    next_label: str     # "Tue, Dec 8 at 9:00 AM", or "" when nothing is open


@dataclass
class Recommendation:
    kind: str
    title: str
    reason: str
    clinics: list


def kind_matches(category_kind, kind):
    return any(word in (category_kind or "").lower() for word in KIND_WORDS[kind])


def _snapshot(response):
    ratings, pain = {}, False
    for a in response.answers.all():
        q = a.question
        if q.answer_type == Question.AnswerType.SCALE:
            try:
                value = int(a.value)
            except (TypeError, ValueError):
                continue
            if 1 <= value <= 5:
                ratings[_describe(q.text, 0)[0]] = value
        elif q.answer_type == Question.AnswerType.BOOLEAN and a.value == "true":
            pain = True
    return {"mood": ratings.get("Mood"), "sleep": ratings.get("Sleep"), "stress": ratings.get("Stress"), "pain": pain}


def _hard(s):
    return (s["mood"] is not None and s["mood"] <= 2) or (s["stress"] is not None and s["stress"] >= 4)


def _very_hard(s):
    return s["mood"] == 1 or s["stress"] == 5


def find_signal(snapshots):
    """snapshots: newest first (up to 3). Returns a Signal or None."""
    if not snapshots:
        return None
    latest = snapshots[0]
    previous = snapshots[1] if len(snapshots) > 1 else None

    if _very_hard(latest):
        return Signal("mental", "A mental wellbeing checkup may help",
                      "Your latest check-in showed a very hard week. Talking with a professional can help, "
                      "and these places offer free checkups.")
    if previous and _hard(latest) and _hard(previous):
        return Signal("mental", "A mental wellbeing checkup may help",
                      "Your last two check-ins showed a tougher stretch with mood and stress. "
                      "A free checkup is a gentle next step.")
    if latest["pain"] or sum(1 for s in snapshots if s["pain"]) >= 2:
        return Signal("physical", "A general checkup may help",
                      "You reported physical pain or discomfort in your recent check-ins. "
                      "A general checkup can help find out why.")
    if previous and all(s["sleep"] is not None and s["sleep"] <= 2 for s in (latest, previous)):
        return Signal("physical", "A general checkup may help",
                      "Your sleep has been low for two check-ins in a row. A general checkup can help look into it.")
    return None


def _already_booked(user, kind, now):
    """True when the user has an upcoming appointment that already covers this kind of checkup."""
    for a in (Appointment.objects.filter(user=user, appointment_date__gte=now.date())
              .select_related("category", "facility").prefetch_related("facility__categories")):
        if (a.appointment_date, a.appointment_time) < (now.date(), now.time()):
            continue
        if a.category is not None:
            if kind_matches(a.category.kind, kind):
                return True
        elif any(kind_matches(c.kind, kind) for c in a.facility.categories.all()):
            return True
    return False


def _clinics(kind):
    q = Q()
    for word in KIND_WORDS[kind]:
        q |= Q(categories__kind__icontains=word)
    options = []
    for f in Facility.objects.filter(q, is_open=True, is_free=True).distinct().prefetch_related("categories").order_by("name"):
        category = next(c for c in f.categories.all() if kind_matches(c.kind, kind))
        slots = available_slots(f)
        first_day = next(iter(slots), None)
        label = ""
        sort_key = (1, datetime.max, f.name)
        if first_day:
            slot_time, slot_label = slots[first_day][0]
            label = f"{first_day.strftime('%a, %b')} {first_day.day} at {slot_label}"
            sort_key = (0, datetime.combine(first_day, slot_time), f.name)
        options.append((sort_key, ClinicOption(f, category.pk, label)))
    options.sort(key=lambda pair: pair[0])
    return [option for _, option in options[:MAX_CLINICS]]


def recommend_for(user, session=None, now=None):
    """The suggestion to show this person on the home screen, or None."""
    now = now or datetime.now(CLINIC_TIMEZONE)
    today = now.date()

    if session is not None:
        hidden_until = session.get(SESSION_KEY)
        if hidden_until and hidden_until >= today.isoformat():
            return None

    recent = list(SurveyResponse.objects.filter(user=user).order_by("-week_start")[:3].prefetch_related("answers__question"))
    if not recent or timezone.localtime(recent[0].submitted_at).date() < today - timedelta(days=RECENT_DAYS):
        return None

    signal = find_signal([_snapshot(r) for r in recent])
    if signal is None or _already_booked(user, signal.kind, now):
        return None
    return Recommendation(signal.kind, signal.title, signal.reason, _clinics(signal.kind))


def hide_for_a_week(session, now=None):
    today = (now or datetime.now(CLINIC_TIMEZONE)).date()
    session[SESSION_KEY] = (today + timedelta(days=HIDE_DAYS)).isoformat()
