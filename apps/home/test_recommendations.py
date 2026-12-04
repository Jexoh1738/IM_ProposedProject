from datetime import date, datetime, time, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import HealthCategory
from apps.facilities.models import Appointment, Facility
from apps.facilities.views import CLINIC_TIMEZONE, available_slots
from apps.surveys.models import Answer, Question, Survey, SurveyResponse

from .recommendations import MAX_CLINICS, SESSION_KEY, find_signal, kind_matches, recommend_for

PASSWORD = "pw12345678"
ALWAYS_OPEN = "Daily, 12:00 AM - 11:00 PM"


def snap(mood=3, sleep=3, stress=3, pain=False):
    return {"mood": mood, "sleep": sleep, "stress": stress, "pain": pain}


class FindSignalTests(TestCase):
    def kind(self, *snaps):
        signal = find_signal(list(snaps))
        return signal.kind if signal else None

    def test_nothing_to_go_on(self):
        self.assertIsNone(find_signal([]))
        self.assertIsNone(self.kind(snap()))

    def test_very_hard_week_alone_is_enough(self):
        self.assertEqual(self.kind(snap(mood=1)), "mental")
        self.assertEqual(self.kind(snap(stress=5)), "mental")

    def test_two_hard_weeks_in_a_row(self):
        self.assertEqual(self.kind(snap(mood=2), snap(stress=4)), "mental")
        self.assertEqual(self.kind(snap(stress=4), snap(stress=4)), "mental")

    def test_one_moderately_hard_week_is_not_enough(self):
        self.assertIsNone(self.kind(snap(mood=2, stress=4)))               # a single week, not extreme
        self.assertIsNone(self.kind(snap(mood=2), snap()))                 # latest hard, previous fine
        self.assertIsNone(self.kind(snap(), snap(mood=2)))                 # old hard week, latest fine

    def test_pain_latest_or_two_of_three(self):
        self.assertEqual(self.kind(snap(pain=True)), "physical")
        self.assertEqual(self.kind(snap(), snap(pain=True), snap(pain=True)), "physical")
        self.assertIsNone(self.kind(snap(), snap(pain=True), snap()))      # once, and not the latest

    def test_two_poor_sleep_weeks_in_a_row(self):
        self.assertEqual(self.kind(snap(sleep=2), snap(sleep=1)), "physical")
        self.assertIsNone(self.kind(snap(sleep=2), snap(sleep=4)))
        self.assertIsNone(self.kind(snap(sleep=2)))                        # one week of poor sleep

    def test_mental_takes_priority_over_physical(self):
        self.assertEqual(self.kind(snap(mood=1, pain=True)), "mental")

    def test_missing_ratings_never_crash(self):
        self.assertIsNone(self.kind({"mood": None, "sleep": None, "stress": None, "pain": False}))

    def test_wording_suggests_and_never_diagnoses(self):
        for s in (snap(mood=1), snap(pain=True), snap(sleep=2)):
            pass
        for signal in (find_signal([snap(mood=1)]), find_signal([snap(pain=True)]),
                       find_signal([snap(sleep=2), snap(sleep=2)]), find_signal([snap(stress=4), snap(stress=4)])):
            text = f"{signal.title} {signal.reason}".lower()
            for word in ("depress", "anxiety", "disorder", "diagnos", "illness", "suicid"):
                self.assertNotIn(word, text)
            self.assertIn("may help" if "may help" in signal.title.lower() else "gentle", text + " gentle")


class KindMatchTests(TestCase):
    def test_spelling_variations_match(self):
        self.assertTrue(kind_matches("mental", "mental"))
        self.assertTrue(kind_matches("Mental_Health", "mental"))
        self.assertTrue(kind_matches("physical", "physical"))
        self.assertTrue(kind_matches("General Health", "physical"))
        self.assertFalse(kind_matches("dental", "physical"))
        self.assertFalse(kind_matches("", "mental"))
        self.assertFalse(kind_matches(None, "mental"))


class RecommendationFixture(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ann@x.y", "ann@x.y", PASSWORD, first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("bo@x.y", "bo@x.y", PASSWORD, first_name="Bo", last_name="Kim")
        self.mental = HealthCategory.objects.create(name="Mental wellbeing", kind="mental")
        self.general = HealthCategory.objects.create(name="General checkup", kind="physical")
        self.dental = HealthCategory.objects.create(name="Dental", kind="dental")
        survey = Survey.objects.create(title="Weekly", kind="weekly")
        scale = Question.AnswerType.SCALE
        self.qs = [Question.objects.create(survey=survey, text=t, answer_type=scale) for t in (
            "How would you rate your mood this week?", "How well have you been sleeping?", "How stressed have you felt?")]
        self.pain_q = Question.objects.create(survey=survey, text="Any pain?", answer_type=Question.AnswerType.BOOLEAN)
        self.note_q = Question.objects.create(survey=survey, text="Bothering you?", answer_type=Question.AnswerType.TEXT)
        self.survey = survey
        self.monday = date.today() - timedelta(days=date.today().weekday())

    def clinic(self, name, categories, hours=ALWAYS_OPEN, **extra):
        f = Facility.objects.create(name=name, address="1 St", city="Cebu City", latitude="10.3", longitude="123.9",
                                    hours=hours, **extra)
        f.categories.set(categories)
        return f

    def checkin(self, weeks_ago, mood=3, sleep=3, stress=3, pain=False, note="ok", user=None, days_old=None):
        user = user or self.user
        r = SurveyResponse.objects.create(user=user, survey=self.survey, week_start=self.monday - timedelta(weeks=weeks_ago))
        for q, v in zip(self.qs, (mood, sleep, stress)):
            Answer.objects.create(response=r, question=q, value=str(v))
        Answer.objects.create(response=r, question=self.pain_q, value="true" if pain else "false")
        Answer.objects.create(response=r, question=self.note_q, value=note)
        if days_old is not None:
            SurveyResponse.objects.filter(pk=r.pk).update(submitted_at=timezone.now() - timedelta(days=days_old))
        return r


class RecommendForTests(RecommendationFixture):
    def test_no_checkins_no_suggestion(self):
        self.clinic("A", [self.mental])
        self.assertIsNone(recommend_for(self.user))

    def test_ordinary_checkin_no_suggestion(self):
        self.clinic("A", [self.mental])
        self.checkin(0)
        self.assertIsNone(recommend_for(self.user))

    def test_hard_week_suggests_only_open_free_clinics_that_offer_it(self):
        good = self.clinic("Good Clinic", [self.mental, self.general])
        self.clinic("General Only", [self.general])
        self.clinic("Dental Only", [self.dental])
        self.clinic("Closed Clinic", [self.mental], is_open=False)
        self.clinic("Paid Clinic", [self.mental], is_free=False)
        self.checkin(0, mood=1)
        rec = recommend_for(self.user)
        self.assertEqual(rec.kind, "mental")
        self.assertEqual([c.facility for c in rec.clinics], [good])
        self.assertEqual(rec.clinics[0].category_id, self.mental.pk)

    def test_at_most_three_and_clinics_with_open_times_come_first(self):
        self.clinic("AAA No Hours", [self.mental], hours="call us")
        for name in ("Bravo", "Charlie", "Delta", "Echo"):
            self.clinic(name, [self.mental])
        self.checkin(0, stress=5)
        rec = recommend_for(self.user)
        self.assertEqual(len(rec.clinics), MAX_CLINICS)
        self.assertTrue(all(c.next_label for c in rec.clinics))          # the no-hours clinic did not make the cut
        firsts = []
        for c in rec.clinics:
            day = next(iter(available_slots(c.facility)))
            firsts.append(datetime.combine(day, available_slots(c.facility)[day][0][0]))
        self.assertEqual(firsts, sorted(firsts))                           # soonest first

    def test_a_clinic_with_no_open_times_is_still_offered_with_a_note(self):
        self.clinic("Call Ahead", [self.mental], hours="call us")
        self.checkin(0, mood=1)
        option = recommend_for(self.user).clinics[0]
        self.assertEqual(option.next_label, "")

    def test_old_checkins_are_ignored(self):
        self.clinic("A", [self.mental])
        self.checkin(0, mood=1, days_old=20)
        self.assertIsNone(recommend_for(self.user))

    def test_two_hard_weeks_but_not_one_moderate_week(self):
        self.clinic("A", [self.mental])
        self.checkin(1, mood=2)
        self.checkin(0, stress=4)
        self.assertEqual(recommend_for(self.user).kind, "mental")

    def test_pain_suggests_a_general_checkup(self):
        general = self.clinic("Gen", [self.general])
        self.clinic("Mental", [self.mental])
        self.checkin(0, pain=True)
        rec = recommend_for(self.user)
        self.assertEqual((rec.kind, [c.facility for c in rec.clinics]), ("physical", [general]))

    def test_no_matching_clinic_still_gives_the_suggestion_with_no_clinics(self):
        self.clinic("Dental Only", [self.dental])
        self.checkin(0, mood=1)
        rec = recommend_for(self.user)
        self.assertEqual((rec.kind, rec.clinics), ("mental", []))

    def test_the_free_text_note_is_never_read(self):
        self.clinic("A", [self.mental])
        self.checkin(0, mood=4, stress=2, note="I feel hopeless and want to disappear")
        self.assertIsNone(recommend_for(self.user))

    def test_other_peoples_checkins_never_count(self):
        self.clinic("A", [self.mental])
        self.checkin(0, mood=1, user=self.other)
        self.assertIsNone(recommend_for(self.user))
        self.assertEqual(recommend_for(self.other).kind, "mental")


class AlreadyBookedTests(RecommendationFixture):
    def setUp(self):
        super().setUp()
        self.mental_clinic = self.clinic("Mental Clinic", [self.mental])
        self.general_clinic = self.clinic("General Clinic", [self.general])
        self.checkin(0, mood=1)
        self.tomorrow = date.today() + timedelta(days=1)

    def book(self, facility, category=None, day=None, user=None):
        return Appointment.objects.create(user=user or self.user, facility=facility, category=category,
                                          appointment_date=day or self.tomorrow, appointment_time=time(9))

    def test_an_upcoming_appointment_of_that_type_hides_the_suggestion(self):
        self.book(self.mental_clinic, self.mental)
        self.assertIsNone(recommend_for(self.user))

    def test_an_appointment_without_a_type_at_a_clinic_offering_it_also_counts(self):
        self.book(self.mental_clinic, None)
        self.assertIsNone(recommend_for(self.user))

    def test_an_appointment_of_another_type_does_not_hide_it(self):
        self.book(self.general_clinic, self.general)
        self.assertEqual(recommend_for(self.user).kind, "mental")

    def test_past_and_other_peoples_appointments_do_not_hide_it(self):
        self.book(self.mental_clinic, self.mental, day=date.today() - timedelta(days=3))
        self.book(self.mental_clinic, self.mental, user=self.other)
        self.assertEqual(recommend_for(self.user).kind, "mental")


class DismissTests(RecommendationFixture):
    def setUp(self):
        super().setUp()
        self.clinic("Mental Clinic", [self.mental])
        self.checkin(0, mood=1)
        self.client.force_login(self.user)

    def test_dismissing_hides_it_for_a_week_then_it_returns(self):
        self.assertContains(self.client.get(reverse("home")), "RECOMMENDED FOR YOU")
        self.client.post(reverse("dismiss_recommendation"))
        self.assertNotContains(self.client.get(reverse("home")), "RECOMMENDED FOR YOU")
        hidden_until = date.fromisoformat(self.client.session[SESSION_KEY])
        self.assertEqual(hidden_until, datetime.now(CLINIC_TIMEZONE).date() + timedelta(days=7))
        later = datetime.now(CLINIC_TIMEZONE) + timedelta(days=8)
        self.assertIsNotNone(recommend_for(self.user, self.client.session, now=later))

    def test_login_required_and_post_only(self):
        self.assertEqual(self.client.get(reverse("dismiss_recommendation")).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(reverse("dismiss_recommendation")).status_code, 302)


class HomeCardTests(RecommendationFixture):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_card_shows_clinics_book_links_and_the_disclaimer(self):
        a = self.clinic("Alpha Clinic", [self.mental])
        self.checkin(0, mood=1)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("RECOMMENDED FOR YOU", html)
        self.assertIn("A mental wellbeing checkup may help", html)
        self.assertIn("Alpha Clinic", html)
        self.assertIn(f"facility={a.pk}&amp;category={self.mental.pk}", html)
        self.assertIn("They are not a diagnosis", html)
        self.assertIn(reverse("help_now"), html)             # mental suggestions also point to Get help now

    def test_physical_suggestion_has_no_crisis_line(self):
        self.clinic("Gen", [self.general])
        self.checkin(0, pain=True)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("A general checkup may help", html)
        self.assertNotIn("Need to talk to someone right now?", html)

    def test_no_signal_no_card(self):
        self.clinic("Alpha", [self.mental])
        self.checkin(0)
        self.assertNotContains(self.client.get(reverse("home")), "RECOMMENDED FOR YOU")

    def test_no_clinics_shows_a_browse_link(self):
        self.checkin(0, mood=1)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("No clinic is listed for this yet", html)
        self.assertIn(reverse("facility_list"), html)

    def test_visitors_never_see_it(self):
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("home")), "RECOMMENDED FOR YOU")

    def test_booking_page_preselects_the_recommended_type(self):
        a = self.clinic("Alpha Clinic", [self.mental, self.general])
        url = reverse("appointment_book") + f"?facility={a.pk}&category={self.mental.pk}"
        self.assertRegex(self.client.get(url).content.decode(), rf'<option value="{self.mental.pk}" selected>')
