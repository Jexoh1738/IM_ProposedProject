from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.user_settings.models import UserPreference

FORM = {"first_name": "Ann", "last_name": "Lee", "email": "ann@example.com", "password": "a-Strong-pass-77"}


class RegistrationConsentTests(TestCase):
    def test_account_is_not_created_without_consent(self):
        r = self.client.post(reverse("register"), FORM)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email="ann@example.com").exists())
        self.assertContains(r, "Privacy Notice and Terms of Use")

    def test_consent_is_recorded_when_given(self):
        r = self.client.post(reverse("register"), {**FORM, "privacy_consent": "on"})
        self.assertRedirects(r, reverse("login"))
        user = User.objects.get(email="ann@example.com")
        self.assertIsNotNone(UserPreference.objects.get(user=user).privacy_consent_at)

    def test_checkbox_links_go_to_the_real_pages(self):
        html = self.client.get(reverse("register")).content.decode()
        self.assertIn(reverse("privacy"), html)
        self.assertIn(reverse("terms"), html)
        self.assertIn('name="privacy_consent"', html)
        self.assertNotIn('href="#">Terms', html)
