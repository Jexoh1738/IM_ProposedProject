from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class ProfileScreenTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alex@example.com",
            email="alex@example.com",
            password="safe-password-123",
            first_name="Alex",
            last_name="Lee",
        )

    def test_profile_requires_login(self):
        response = self.client.get(reverse("profile"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('profile')}")

    def test_settings_updates_the_logged_in_user(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("user_settings"),
            {"first_name": "Alexis", "last_name": "Lee", "email": "alexis@example.com"},
        )
        self.assertRedirects(response, reverse("user_settings"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "alexis@example.com")
        self.assertEqual(self.user.username, "alexis@example.com")

    def test_preferences_save_and_persist(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("user_settings"))
        self.assertContains(page, "Save preferences")
        response = self.client.post(reverse("user_settings"), {
            "form": "preferences", "reminder_day": "4", "weekly_reminder": "on",
        })
        self.assertEqual(response.status_code, 302)
        prefs = self.user.preferences
        prefs.refresh_from_db()
        self.assertTrue(prefs.weekly_reminder)
        self.assertEqual(prefs.reminder_day, 4)
        self.assertFalse(prefs.appointment_reminders)  # unticked box = off

    def test_preferences_ignore_bad_day(self):
        self.client.force_login(self.user)
        self.client.post(reverse("user_settings"), {"form": "preferences", "reminder_day": "99"})
        self.user.preferences.refresh_from_db()
        self.assertEqual(self.user.preferences.reminder_day, 0)
