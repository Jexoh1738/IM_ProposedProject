from datetime import date, datetime, time, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import HealthCategory
from apps.surveys.models import Answer, Question, Survey, SurveyResponse
from apps.user_settings.models import UserPreference
from apps.user_settings.reminders import home_reminders

from .models import Appointment, CheckupVisit, Facility
from .views import CLINIC_TIMEZONE, available_slots

PASSWORD = "pw12345678"


def today():
    return datetime.now(CLINIC_TIMEZONE).date()


class VisitFixture(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ann@x.y", "ann@x.y", PASSWORD, first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("bo@x.y", "bo@x.y", PASSWORD, first_name="Bo", last_name="Kim")
        self.general = HealthCategory.objects.create(name="General checkup", kind="physical")
        self.mental = HealthCategory.objects.create(name="Mental wellbeing", kind="mental")
        self.dental = HealthCategory.objects.create(name="Dental", kind="dental")
        self.clinic = Facility.objects.create(name="Test Clinic", address="1 St", city="Cebu City",
                                              latitude="10.3", longitude="123.9", hours="Daily, 12:00 AM - 11:00 PM")
        self.clinic.categories.set([self.general, self.mental])
        self.client.force_login(self.user)

    def appt(self, days_ago=1, hh=9, user=None, **extra):
        user = user or self.user
        return Appointment.objects.create(user=user, facility=self.clinic, appointment_date=today() - timedelta(days=days_ago),
                                          appointment_time=time(hh), **extra)

    def answer(self, appointment, **data):
        return self.client.post(reverse("appointment_outcome", args=[appointment.pk]), data)


class BookingTypeTests(VisitFixture):
    def book(self, **extra):
        day = next(iter(available_slots(self.clinic)))
        slot = available_slots(self.clinic)[day][0][0]
        return self.client.post(reverse("appointment_book"),
                                {"facility": self.clinic.pk, "day": day.isoformat(), "time": slot.isoformat(), **extra})

    def test_chosen_type_is_saved(self):
        self.book(category=self.mental.pk)
        self.assertEqual(Appointment.objects.get().category, self.mental)

    def test_a_type_the_clinic_does_not_offer_is_ignored(self):
        self.book(category=self.dental.pk)
        self.assertIsNone(Appointment.objects.get().category)

    def test_type_is_optional_and_garbage_is_ignored(self):
        self.book(category="")
        self.assertIsNone(Appointment.objects.get().category)
        Appointment.objects.all().delete()
        self.book(category="banana")
        self.assertIsNone(Appointment.objects.get().category)

    def test_booking_page_offers_the_clinics_types_and_preselects(self):
        url = reverse("appointment_book") + f"?facility={self.clinic.pk}&category={self.mental.pk}"
        html = self.client.get(url).content.decode()
        self.assertIn('name="category"', html)
        self.assertIn("General checkup", html)
        self.assertNotIn("Dental", html)
        self.assertRegex(html, rf'<option value="{self.mental.pk}" selected>')


class OutcomeTests(VisitFixture):
    def test_login_required_and_post_only(self):
        a = self.appt()
        self.client.logout()
        self.assertEqual(self.answer(a, outcome="missed").status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("appointment_outcome", args=[a.pk])).status_code, 405)

    def test_went_creates_a_visit_and_updates_the_appointment(self):
        a = self.appt()
        r = self.answer(a, outcome="attended", category=self.mental.pk, experience="good")
        self.assertRedirects(r, reverse("appointment_list") + "#past")
        a.refresh_from_db()
        visit = CheckupVisit.objects.get()
        self.assertEqual((a.outcome, a.category), ("attended", self.mental))
        self.assertEqual((visit.user, visit.facility, visit.category, visit.visited_at, visit.appointment, visit.experience),
                         (self.user, self.clinic, self.mental, a.appointment_date, a, "good"))

    def test_the_type_chosen_when_booking_is_used_if_none_is_sent(self):
        a = self.appt(category=self.general)
        self.answer(a, outcome="attended")
        self.assertEqual(CheckupVisit.objects.get().category, self.general)

    def test_went_needs_a_type_when_there_is_none(self):
        a = self.appt()
        self.answer(a, outcome="attended")
        self.assertFalse(CheckupVisit.objects.exists())
        a.refresh_from_db()
        self.assertEqual(a.outcome, "")

    def test_a_type_outside_the_clinics_list_is_not_accepted(self):
        a = self.appt()
        self.answer(a, outcome="attended", category=self.dental.pk)   # clinic lists General + Mental only
        self.assertFalse(CheckupVisit.objects.exists())

    def test_clinic_with_no_listed_types_accepts_any_type(self):
        self.clinic.categories.clear()
        a = self.appt()
        self.answer(a, outcome="attended", category=self.dental.pk)
        self.assertEqual(CheckupVisit.objects.get().category, self.dental)

    def test_invalid_experience_is_stored_blank(self):
        a = self.appt()
        self.answer(a, outcome="attended", category=self.general.pk, experience="amazing!!")
        self.assertEqual(CheckupVisit.objects.get().experience, "")

    def test_did_not_go_records_no_visit(self):
        a = self.appt()
        self.answer(a, outcome="missed")
        a.refresh_from_db()
        self.assertEqual(a.outcome, "missed")
        self.assertFalse(CheckupVisit.objects.exists())

    def test_cannot_answer_before_the_appointment_has_happened(self):
        future = Appointment.objects.create(user=self.user, facility=self.clinic,
                                            appointment_date=today() + timedelta(days=1), appointment_time=time(9))
        self.answer(future, outcome="attended", category=self.general.pk)
        future.refresh_from_db()
        self.assertEqual(future.outcome, "")
        self.assertFalse(CheckupVisit.objects.exists())

    def test_answering_twice_does_not_duplicate(self):
        a = self.appt()
        self.answer(a, outcome="attended", category=self.general.pk)
        self.answer(a, outcome="attended", category=self.general.pk)
        self.answer(a, outcome="missed")
        a.refresh_from_db()
        self.assertEqual((CheckupVisit.objects.count(), a.outcome), (1, "attended"))

    def test_unknown_choice_changes_nothing(self):
        a = self.appt()
        self.answer(a, outcome="maybe")
        a.refresh_from_db()
        self.assertEqual(a.outcome, "")

    def test_someone_elses_appointment_is_a_404(self):
        theirs = self.appt(user=self.other)
        self.assertEqual(self.answer(theirs, outcome="missed").status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.outcome, "")


class MyAppointmentsPageTests(VisitFixture):
    def test_past_shows_the_form_the_outcome_or_nothing_for_upcoming(self):
        pending = self.appt(days_ago=1, hh=9)
        went = self.appt(days_ago=2, hh=10, outcome="attended")
        CheckupVisit.objects.create(user=self.user, facility=self.clinic, category=self.general,
                                    visited_at=went.appointment_date, appointment=went, experience="okay")
        self.appt(days_ago=3, hh=11, outcome="missed")
        html = self.client.get(reverse("appointment_list")).content.decode()
        self.assertEqual(html.count("Did you go? Tell us how it went"), 1)
        self.assertIn(reverse("appointment_outcome", args=[pending.pk]), html)
        self.assertNotIn(reverse("appointment_outcome", args=[went.pk]), html)
        self.assertIn("Visited &middot; It was okay", html.replace("·", "&middot;"))
        self.assertIn("Didn&#x27;t go", html.replace("Didn't go", "Didn&#x27;t go"))

    def test_upcoming_appointments_have_no_followup_form(self):
        Appointment.objects.create(user=self.user, facility=self.clinic,
                                   appointment_date=today() + timedelta(days=2), appointment_time=time(9))
        self.assertNotIn("appointment_outcome", self.client.get(reverse("appointment_list")).content.decode())
        self.assertNotIn("/outcome/", self.client.get(reverse("appointment_list")).content.decode())


class FollowUpReminderTests(VisitFixture):
    def texts(self):
        return [r["text"] for r in home_reminders(self.user) if r["text"].startswith("How was")]

    def test_yesterdays_unanswered_appointment_is_asked_about(self):
        self.appt(days_ago=1)
        self.assertEqual(len(self.texts()), 1)
        self.assertIn("Test Clinic", self.texts()[0])
        self.assertIn("How was your appointment", self.client.get(reverse("home")).content.decode())

    def test_not_asked_too_early_too_late_or_twice(self):
        self.appt(days_ago=0, hh=0)                                     # today: wait until tomorrow
        self.assertEqual(self.texts(), [])
        self.appt(days_ago=15, hh=9)                                    # too long ago
        self.assertEqual(self.texts(), [])
        answered = self.appt(days_ago=2, hh=9, outcome="missed")        # already answered
        self.assertEqual(self.texts(), [])
        self.assertEqual(answered.outcome, "missed")

    def test_only_the_most_recent_one_is_shown(self):
        self.appt(days_ago=5)
        self.appt(days_ago=1)
        self.assertEqual(len(self.texts()), 1)

    def test_switching_appointment_reminders_off_also_switches_this_off(self):
        self.appt(days_ago=1)
        prefs, _ = UserPreference.objects.get_or_create(user=self.user)
        prefs.appointment_reminders = False
        prefs.save()
        self.assertEqual(self.texts(), [])

    def test_other_peoples_appointments_never_appear(self):
        self.appt(days_ago=1, user=self.other)
        self.assertEqual(self.texts(), [])


class LinkCheckinToVisitTests(VisitFixture):
    def setUp(self):
        super().setUp()
        self.survey = Survey.objects.create(title="Weekly", kind="weekly")
        scale, boolean, text = Question.AnswerType.SCALE, Question.AnswerType.BOOLEAN, Question.AnswerType.TEXT
        self.questions = [
            Question.objects.create(survey=self.survey, text="How would you rate your mood this week?", answer_type=scale),
            Question.objects.create(survey=self.survey, text="How well have you been sleeping?", answer_type=scale),
            Question.objects.create(survey=self.survey, text="How stressed have you felt?", answer_type=scale),
            Question.objects.create(survey=self.survey, text="Any pain?", answer_type=boolean),
            Question.objects.create(survey=self.survey, text="Bothering you?", answer_type=text),
        ]

    def submit(self):
        data = {f"q_{q.pk}": v for q, v in zip(self.questions, ["3", "3", "3", "false", "ok"])}
        self.client.post(reverse("survey_take", args=[self.survey.pk]), data)
        return SurveyResponse.objects.get(user=self.user)

    def visit(self, days_ago):
        return CheckupVisit.objects.create(user=self.user, facility=self.clinic, category=self.general,
                                           visited_at=timezone.localdate() - timedelta(days=days_ago))

    def test_checkin_after_a_recent_visit_is_linked(self):
        visit = self.visit(3)
        self.assertEqual(self.submit().visit, visit)

    def test_an_old_visit_or_no_visit_links_nothing(self):
        self.visit(30)
        self.assertIsNone(self.submit().visit)

    def test_a_visit_in_the_future_is_not_linked(self):
        self.visit(-2)
        self.assertIsNone(self.submit().visit)

    def test_the_most_recent_visit_wins_and_an_existing_link_is_kept(self):
        older, newer = self.visit(10), self.visit(2)
        response = self.submit()
        self.assertEqual(response.visit, newer)
        self.visit(1)                       # a newer visit appears, then the check-in is updated
        self.assertEqual(self.submit().visit, newer)

    def test_history_shows_the_after_your_visit_tag(self):
        self.visit(2)
        self.submit()
        html = self.client.get(reverse("survey_history")).content.decode()
        self.assertIn("AFTER YOUR VISIT", html)
        self.assertIn("Test Clinic", html)

    def test_history_without_a_visit_has_no_tag(self):
        self.submit()
        self.assertNotIn("AFTER YOUR VISIT", self.client.get(reverse("survey_history")).content.decode())


class ExportAndDeleteTests(VisitFixture):
    def test_export_includes_type_outcome_and_how_it_went(self):
        a = self.appt(outcome="attended", category=self.mental)
        CheckupVisit.objects.create(user=self.user, facility=self.clinic, category=self.mental,
                                    visited_at=a.appointment_date, appointment=a, experience="good")
        import json
        data = json.loads(self.client.post(reverse("export_my_data")).content)
        self.assertEqual(data["appointments"][0]["checkup_type"], "Mental wellbeing")
        self.assertEqual(data["appointments"][0]["outcome"], "Went")
        self.assertEqual(data["visits"][0]["how_it_went"], "It helped")

    def test_deleting_the_account_removes_visits_but_not_the_clinic(self):
        a = self.appt(outcome="attended", category=self.mental)
        CheckupVisit.objects.create(user=self.user, facility=self.clinic, category=self.mental,
                                    visited_at=a.appointment_date, appointment=a)
        self.client.post(reverse("delete_my_account"), {"password": PASSWORD, "confirm": "yes"})
        self.assertFalse(CheckupVisit.objects.exists())
        self.assertFalse(Appointment.objects.exists())
        self.assertTrue(Facility.objects.filter(pk=self.clinic.pk).exists())
