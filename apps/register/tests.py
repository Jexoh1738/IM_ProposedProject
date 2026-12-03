from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class RegistrationDatabaseTests(TestCase):
    def test_registration_creates_a_user_with_a_hashed_password(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Test",
                "last_name": "Student",
                "email": "test.student@example.com",
                "password": "safe-password-123",
                "privacy_consent": "on",
            },
        )

        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="test.student@example.com")
        self.assertEqual(user.email, "test.student@example.com")
        self.assertTrue(user.check_password("safe-password-123"))
        self.assertNotEqual(user.password, "safe-password-123")


class RegistrationPasswordRuleTests(TestCase):
    def register(self, password, first_name="Test"):
        return self.client.post(reverse("register"), {
            "first_name": first_name, "last_name": "Student",
            "email": "rule.student@example.com", "password": password, "privacy_consent": "on",
        })

    def test_weak_passwords_are_rejected(self):
        for password in ["password", "12345678", "qwerty123"]:  # too common / all digits
            r = self.register(password)
            self.assertEqual(r.status_code, 200, password)
        self.assertFalse(User.objects.filter(username="rule.student@example.com").exists())

    def test_password_too_similar_to_the_name_is_rejected(self):
        self.register("jonathan123", first_name="Jonathan")
        self.assertFalse(User.objects.filter(username="rule.student@example.com").exists())

    def test_a_good_password_still_works(self):
        self.assertRedirects(self.register("blue-lantern-482"), reverse("login"))

