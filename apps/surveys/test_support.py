from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Answer, Question, Survey, SurveyResponse
from .support import needs_support


class SupportFixture(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        survey = Survey.objects.create(title="Weekly", kind="weekly")
        scale = Question.AnswerType.SCALE
        self.mood = Question.objects.create(survey=survey, text="How would you rate your mood this week?", answer_type=scale)
        self.sleep = Question.objects.create(survey=survey, text="How well have you been sleeping?", answer_type=scale)
        self.stress = Question.objects.create(survey=survey, text="How stressed have you felt?", answer_type=scale)
        self.pain = Question.objects.create(survey=survey, text="Any pain?", answer_type=Question.AnswerType.BOOLEAN)
        self.note = Question.objects.create(survey=survey, text="Bothering you?", answer_type=Question.AnswerType.TEXT)
        self.survey = survey

    def checkin(self, mood, sleep, stress, note="fine"):
        r = SurveyResponse.objects.create(user=self.user, survey=self.survey, week_start=date(2026, 11, 30))
        for q, v in [(self.mood, mood), (self.sleep, sleep), (self.stress, stress), (self.pain, "false"), (self.note, note)]:
            Answer.objects.create(response=r, question=q, value=str(v))
        return r


class NeedsSupportTests(SupportFixture):
    def check(self, mood, sleep, stress, note="fine"):
        r = self.checkin(mood, sleep, stress, note)
        return needs_support(r.answers.select_related("question"))

    def test_truth_table(self):
        cases = {
            (3, 3, 3): False, (5, 5, 1): False, (4, 2, 4): False, (3, 1, 4): False,
            (1, 3, 3): True,    # lowest mood
            (3, 3, 5): True,    # highest stress
            (2, 3, 4): True,    # low mood together with high stress
            (2, 3, 3): False, (3, 3, 4): False,
        }
        for (mood, sleep, stress), expected in cases.items():
            SurveyResponse.objects.all().delete()
            self.assertEqual(self.check(mood, sleep, stress), expected, (mood, sleep, stress))

    def test_the_free_text_note_never_changes_the_result(self):
        self.assertFalse(self.check(4, 4, 2, note="I feel hopeless"))   # only the ratings are read

    def test_odd_values_do_not_crash(self):
        r = self.checkin(3, 3, 3)
        Answer.objects.filter(response=r, question=self.mood).update(value="banana")
        self.assertFalse(needs_support(r.answers.select_related("question")))


class DonePageSupportTests(SupportFixture):
    def page(self, mood, sleep, stress):
        r = self.checkin(mood, sleep, stress)
        self.client.force_login(self.user)
        return self.client.get(reverse("survey_done", args=[r.pk])).content.decode()

    def test_hard_week_shows_the_support_card(self):
        html = self.page(1, 2, 5)
        self.assertIn("support-card", html)
        self.assertIn("This week sounds like it has been hard.", html)
        self.assertIn(reverse("help_now"), html)
        self.assertNotIn("done-help", html)

    def test_ordinary_week_shows_only_the_quiet_link(self):
        html = self.page(4, 4, 2)
        self.assertNotIn("support-card", html)
        self.assertIn("done-help", html)
        self.assertIn(reverse("help_now"), html)
