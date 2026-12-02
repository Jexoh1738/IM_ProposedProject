from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Answer, Question, Survey, SurveyResponse
from .progress import build_progress


class ProgressFixture(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("b@x.y", "b@x.y", "pw12345678")
        survey = Survey.objects.create(title="Weekly", kind="weekly")
        self.mood, self.sleep, self.stress = (
            Question.objects.create(survey=survey, text=t, answer_type=Question.AnswerType.SCALE)
            for t in ("How would you rate your mood this week?", "How well have you been sleeping?",
                      "How stressed have you felt?"))
        self.pain = Question.objects.create(survey=survey, text="Any pain?", answer_type=Question.AnswerType.BOOLEAN)
        self.text = Question.objects.create(survey=survey, text="Bothering you?", answer_type=Question.AnswerType.TEXT)
        self.survey = survey

    def checkin(self, user, week, mood, sleep, stress, pain="false", text="ok"):
        r = SurveyResponse.objects.create(user=user, survey=self.survey, week_start=week)
        for q, v in [(self.mood, mood), (self.sleep, sleep), (self.stress, stress), (self.pain, pain), (self.text, text)]:
            Answer.objects.create(response=r, question=q, value=str(v))
        return r


class BuildProgressTests(ProgressFixture):
    def test_no_checkins(self):
        chart = build_progress(self.user)
        self.assertEqual((chart["n"], chart["metrics"]), (0, []))

    def test_only_rating_questions_are_charted_in_order(self):
        self.checkin(self.user, date(2026, 11, 2), 3, 4, 2)
        self.assertEqual([m["label"] for m in build_progress(self.user)["metrics"]], ["Mood", "Sleep", "Stress"])

    def test_latest_change_average_and_trend(self):
        self.checkin(self.user, date(2026, 11, 2), 2, 3, 4)
        self.checkin(self.user, date(2026, 11, 9), 3, 3, 2)
        mood, sleep, stress = build_progress(self.user)["metrics"]
        self.assertEqual((mood["latest"], mood["change"], mood["average"], mood["trend"]), (3, 1, 2.5, "better"))
        self.assertEqual(mood["change_text"], "Up 1 from your last check-in.")
        self.assertEqual((sleep["change"], sleep["trend"]), (0, "steady"))
        self.assertEqual(sleep["change_text"], "Same as your last check-in.")
        # stress fell by 2, and for stress lower is better
        self.assertEqual((stress["latest"], stress["change"], stress["trend"]), (2, -2, "better"))
        self.assertEqual(stress["change_text"], "Down 2 from your last check-in.")

    def test_rising_stress_is_flagged_as_worse(self):
        self.checkin(self.user, date(2026, 11, 2), 3, 3, 2)
        self.checkin(self.user, date(2026, 11, 9), 3, 3, 4)
        self.assertEqual(build_progress(self.user)["metrics"][2]["trend"], "worse")

    def test_single_checkin_has_no_trend(self):
        self.checkin(self.user, date(2026, 11, 2), 3, 4, 2)
        mood = build_progress(self.user)["metrics"][0]
        self.assertEqual((mood["trend"], mood["segments"], len(mood["points"])), ("steady", [], 1))
        self.assertIn("Check in again", mood["change_text"])

    def test_only_the_last_12_checkins_and_oldest_first(self):
        for i in range(15):
            self.checkin(self.user, date(2026, 1, 5) + timedelta(weeks=i), 3, 3, 3)
        chart = build_progress(self.user)
        self.assertEqual(chart["n"], 12)
        self.assertEqual(chart["weeks"][0]["label"], "Jan 26")  # the 4th check-in is the oldest kept

    def test_other_users_data_never_leaks(self):
        self.checkin(self.user, date(2026, 11, 2), 1, 1, 5)
        self.checkin(self.other, date(2026, 11, 2), 5, 5, 1)
        self.assertEqual(build_progress(self.user)["metrics"][0]["latest"], 1)

    def test_bad_values_are_ignored_not_fatal(self):
        r = self.checkin(self.user, date(2026, 11, 2), 3, 3, 3)
        Answer.objects.filter(response=r, question=self.mood).update(value="banana")
        Answer.objects.filter(response=r, question=self.sleep).update(value="9")
        chart = build_progress(self.user)
        self.assertEqual([m["label"] for m in chart["metrics"]], ["Stress"])

    def test_points_stay_inside_the_chart(self):
        for i, v in enumerate([1, 5, 3]):
            self.checkin(self.user, date(2026, 11, 2) + timedelta(weeks=i), v, v, v)
        chart = build_progress(self.user)
        for m in chart["metrics"]:
            for p in m["points"]:
                self.assertTrue(chart["left"] <= p["x"] <= chart["right"])
                self.assertTrue(0 < p["y"] < chart["bottom"] + 1)
        mood = chart["metrics"][0]["points"]
        self.assertGreater(mood[0]["y"], mood[1]["y"])  # value 1 is lower on the chart than value 5


class ProgressPageTests(ProgressFixture):
    def test_login_required(self):
        r = self.client.get(reverse("survey_progress"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])

    def test_empty_state(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("survey_progress")).content.decode()
        self.assertIn("Nothing to chart yet", html)
        self.assertNotIn("<polyline", html)

    def test_chart_summary_and_table_render(self):
        self.checkin(self.user, date(2026, 11, 2), 2, 3, 4)
        self.checkin(self.user, date(2026, 11, 9), 4, 3, 2)
        self.client.force_login(self.user)
        html = self.client.get(reverse("survey_progress")).content.decode()
        self.assertEqual(html.count("<polyline"), 3)             # one line each for mood, sleep, stress
        self.assertEqual(html.count('class="series-dot"'), 6)    # 3 metrics x 2 weeks
        self.assertIn("Up 2 from your last check-in.", html)
        self.assertIn('role="img"', html)
        self.assertIn("View these numbers as a table", html)
        self.assertNotIn("&amp;ndash;", html)

    def test_history_and_home_link_to_progress(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("survey_history")), reverse("survey_progress"))
        self.assertContains(self.client.get(reverse("home")), reverse("survey_progress"))
