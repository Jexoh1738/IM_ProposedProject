from datetime import date, datetime

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import HealthCategory
from apps.facilities.models import CheckupVisit, Facility

from .models import Answer, Question, Survey, SurveyResponse
from .progress import build_progress


class VisitProgressFixture(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        survey = Survey.objects.create(title="Weekly", kind="weekly")
        scale = Question.AnswerType.SCALE
        self.qs = [Question.objects.create(survey=survey, text=t, answer_type=scale) for t in (
            "How would you rate your mood this week?", "How well have you been sleeping?", "How stressed have you felt?")]
        self.survey = survey
        self.clinic = Facility.objects.create(name="Test Clinic", address="1 St", city="Cebu", latitude="10.3",
                                              longitude="123.9", hours="Mon-Fri, 8:00 AM - 5:00 PM")
        self.cat = HealthCategory.objects.create(name="Mental wellbeing", kind="mental")

    def checkin(self, week, submitted, mood, sleep, stress):
        r = SurveyResponse.objects.create(user=self.user, survey=self.survey, week_start=week)
        SurveyResponse.objects.filter(pk=r.pk).update(
            submitted_at=timezone.make_aware(datetime(submitted.year, submitted.month, submitted.day, 12)))
        for q, v in zip(self.qs, (mood, sleep, stress)):
            Answer.objects.create(response=r, question=q, value=str(v))

    def visit(self, when):
        return CheckupVisit.objects.create(user=self.user, facility=self.clinic, category=self.cat, visited_at=when)


class SinceCheckupTests(VisitProgressFixture):
    def setUp(self):
        super().setUp()
        for week, mood, sleep, stress in [(date(2026, 11, 2), 2, 2, 4), (date(2026, 11, 9), 3, 3, 4),
                                          (date(2026, 11, 16), 3, 3, 5), (date(2026, 11, 23), 4, 4, 2),
                                          (date(2026, 11, 30), 5, 4, 2)]:
            self.checkin(week, week, mood, sleep, stress)

    def test_no_visit_means_no_comparison(self):
        chart = build_progress(self.user)
        self.assertEqual((chart["marker"], chart["since"]), (None, None))

    def test_before_and_since_averages_and_direction(self):
        self.visit(date(2026, 11, 19))
        chart = build_progress(self.user)
        since = chart["since"]
        self.assertEqual((since["n_before"], since["n_after"], since["facility"], since["category"]),
                         (3, 2, "Test Clinic", "Mental wellbeing"))
        mood, sleep, stress = since["rows"]
        self.assertEqual((mood["before"], mood["after"], mood["word"], mood["trend"]), (2.7, 4.5, "up 1.8", "better"))
        self.assertEqual((stress["before"], stress["after"], stress["word"]), (4.3, 2.0, "down 2.3"))
        self.assertEqual(stress["trend"], "better")      # for stress, down is good

    def test_marker_sits_between_the_two_neighbouring_checkins(self):
        self.visit(date(2026, 11, 19))
        chart = build_progress(self.user)
        self.assertTrue(chart["weeks"][2]["x"] < chart["marker"]["x"] < chart["weeks"][3]["x"])

    def test_a_visit_after_every_checkin_or_before_all_of_them_gives_nothing(self):
        self.visit(date(2026, 12, 20))
        self.assertIsNone(build_progress(self.user)["since"])
        CheckupVisit.objects.all().delete()
        self.visit(date(2026, 10, 1))
        self.assertIsNone(build_progress(self.user)["since"])

    def test_only_the_most_recent_visit_is_used(self):
        self.visit(date(2026, 11, 5))
        self.visit(date(2026, 11, 19))
        self.assertEqual(build_progress(self.user)["since"]["n_before"], 3)

    def test_other_peoples_visits_are_ignored(self):
        other = User.objects.create_user("b@x.y", "b@x.y", "pw12345678")
        CheckupVisit.objects.create(user=other, facility=self.clinic, category=self.cat, visited_at=date(2026, 11, 19))
        self.assertIsNone(build_progress(self.user)["since"])

    def test_page_shows_the_marker_and_the_honest_caveat(self):
        self.visit(date(2026, 11, 19))
        self.client.force_login(self.user)
        html = self.client.get(reverse("survey_progress")).content.decode()
        self.assertIn("Since your checkup", html)
        self.assertIn('class="visit-line"', html)
        self.assertIn("cannot show whether the checkup caused any change", html)
        self.assertIn("Up 1.8".lower(), html.lower().replace("up 1.8", "up 1.8"))

    def test_page_without_a_visit_has_neither(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("survey_progress")).content.decode()
        self.assertNotIn("Since your checkup", html)
        self.assertNotIn("visit-line", html)
