import json
from datetime import date, time

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.facilities.models import Appointment, Facility, SavedFacility
from apps.surveys.models import Answer, Question, Survey, SurveyResponse

from .models import UserPreference
from .views import MAX_DELETE_ATTEMPTS

PASSWORD = "pw12345678"


class PrivacyFixture(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ann@x.y", "ann@x.y", PASSWORD, first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("bo@x.y", "bo@x.y", PASSWORD, first_name="Bo", last_name="Kim")
        self.survey = Survey.objects.create(title="Weekly", kind="weekly")
        self.q_mood = Question.objects.create(survey=self.survey, text="How would you rate your mood this week?",
                                              answer_type=Question.AnswerType.SCALE)
        self.q_text = Question.objects.create(survey=self.survey, text="What is bothering you?",
                                              answer_type=Question.AnswerType.TEXT)
        self.clinic = Facility.objects.create(name="Test Clinic", address="1 St", city="Cebu City",
                                              latitude="10.3", longitude="123.9", hours="Mon-Fri, 8:00 AM - 5:00 PM")
        self.fill(self.user, "SECRET-NOTE-ANN", 2)
        self.fill(self.other, "SECRET-NOTE-BO", 5)

    def fill(self, user, note, mood):
        r = SurveyResponse.objects.create(user=user, survey=self.survey, week_start=date(2026, 11, 30))
        Answer.objects.create(response=r, question=self.q_mood, value=str(mood))
        Answer.objects.create(response=r, question=self.q_text, value=note)
        Appointment.objects.create(user=user, facility=self.clinic, appointment_date=date(2026, 12, 8),
                                   appointment_time=time(9) if user == self.user else time(10))
        SavedFacility.objects.create(user=user, facility=self.clinic)
        UserPreference.objects.get_or_create(user=user)


class ExportTests(PrivacyFixture):
    def test_login_required_and_post_only(self):
        self.assertEqual(self.client.post(reverse("export_my_data")).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("export_my_data")).status_code, 405)

    def test_download_contains_only_my_data(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("export_my_data"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn("wellspace-data-", r["Content-Disposition"])
        self.assertEqual(r["Cache-Control"], "no-store")
        text = r.content.decode()
        data = json.loads(text)
        self.assertEqual(data["account"]["email"], "ann@x.y")
        self.assertEqual(data["check_ins"][0]["answers"][1]["answer"], "SECRET-NOTE-ANN")
        self.assertEqual(data["appointments"][0]["clinic"], "Test Clinic")
        self.assertEqual(data["saved_places"][0]["clinic"], "Test Clinic")
        self.assertEqual(data["preferences"]["weekly_reminder"], True)
        # never someone else's data, never the password
        self.assertNotIn("SECRET-NOTE-BO", text)
        self.assertNotIn("bo@x.y", text)
        self.assertNotIn("password", text.lower())
        self.assertNotIn("pbkdf2", text)

    def test_export_works_for_someone_with_no_data(self):
        newcomer = User.objects.create_user("c@x.y", "c@x.y", PASSWORD)
        self.client.force_login(newcomer)
        data = json.loads(self.client.post(reverse("export_my_data")).content)
        self.assertEqual((data["check_ins"], data["appointments"], data["saved_places"]), ([], [], []))
        self.assertIsNone(data["preferences"])


class DeleteAccountTests(PrivacyFixture):
    url = None

    def delete(self, password=PASSWORD, confirm="yes"):
        data = {"password": password}
        if confirm:
            data["confirm"] = confirm
        return self.client.post(reverse("delete_my_account"), data)

    def test_login_required_and_post_only(self):
        self.assertEqual(self.client.post(reverse("delete_my_account")).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("delete_my_account")).status_code, 405)

    def test_wrong_password_deletes_nothing(self):
        self.client.force_login(self.user)
        self.delete(password="nope")
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        self.assertEqual(SurveyResponse.objects.filter(user=self.user).count(), 1)

    def test_must_tick_the_confirmation_box(self):
        self.client.force_login(self.user)
        self.delete(confirm="")
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_correct_password_deletes_everything_and_logs_out(self):
        self.client.force_login(self.user)
        r = self.delete()
        self.assertRedirects(r, reverse("home"))
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        for model in (SurveyResponse, Appointment, SavedFacility, UserPreference):
            self.assertEqual(model.objects.filter(user_id=self.user.pk).count(), 0, model.__name__)
        self.assertEqual(Answer.objects.filter(response__user_id=self.user.pk).count(), 0)
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)        # logged out
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_other_people_are_untouched_and_the_slot_is_freed(self):
        self.client.force_login(self.user)
        self.delete()
        self.assertTrue(User.objects.filter(pk=self.other.pk).exists())
        self.assertEqual(SurveyResponse.objects.filter(user=self.other).count(), 1)
        self.assertEqual(Answer.objects.filter(response__user=self.other).count(), 2)
        self.assertEqual(Appointment.objects.filter(user=self.other).count(), 1)
        self.assertFalse(Appointment.objects.filter(appointment_time=time(9)).exists())  # Ann's 9:00 slot is free
        self.assertEqual(Facility.objects.filter(pk=self.clinic.pk).count(), 1)          # the clinic itself stays

    def test_administrators_cannot_use_this_form(self):
        admin = User.objects.create_superuser("root", "root@x.y", PASSWORD)
        self.client.force_login(admin)
        self.delete()
        self.assertTrue(User.objects.filter(pk=admin.pk).exists())

    def test_repeated_wrong_passwords_lock_deleting_for_a_while(self):
        self.client.force_login(self.user)
        for _ in range(MAX_DELETE_ATTEMPTS):
            self.delete(password="nope")
        self.delete()   # even the right password is refused during the lock
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        cache.clear()   # lock expires
        self.delete()
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())


class AcceptPrivacyAndTabTests(PrivacyFixture):
    def test_accepting_records_the_time_once(self):
        self.client.force_login(self.user)
        self.assertIsNone(UserPreference.objects.get(user=self.user).privacy_consent_at)
        self.client.post(reverse("accept_privacy"))
        first = UserPreference.objects.get(user=self.user).privacy_consent_at
        self.assertIsNotNone(first)
        self.client.post(reverse("accept_privacy"))
        self.assertEqual(UserPreference.objects.get(user=self.user).privacy_consent_at, first)

    def test_settings_page_has_the_privacy_tab(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("user_settings")).content.decode()
        self.assertIn('data-tab="privacy"', html)
        self.assertIn('id="privacy"', html)
        self.assertIn(reverse("export_my_data"), html)
        self.assertIn(reverse("delete_my_account"), html)
        self.assertIn("I have read the Privacy Notice", html)        # not accepted yet
        self.client.post(reverse("accept_privacy"))
        html = self.client.get(reverse("user_settings")).content.decode()
        self.assertIn("You accepted the", html)
        self.assertNotIn("I have read the Privacy Notice", html)
