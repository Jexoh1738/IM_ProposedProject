import re

from django.core import mail
from django.core.cache import cache
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class LoginScreenTests(TestCase):
    def test_valid_login_redirects_to_personalized_home(self):
        User.objects.create_user(
            username="student@example.com",
            email="student@example.com",
            password="safe-password-123",
            first_name="Student",
        )

        response = self.client.post(
            reverse("login"),
            {"email": "student@example.com", "password": "safe-password-123"},
        )

        self.assertRedirects(response, reverse("home"))


class LogoutTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        User.objects.create_user("a@b.c", "a@b.c", "pw12345678")
        self.client.login(username="a@b.c", password="pw12345678")

    def test_post_logs_out_and_redirects_home(self):
        response = self.client.post("/login/logout/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/profile/").status_code, 302)  # protected again

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get("/login/logout/").status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)  # still logged in


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ann@example.com", "ann@example.com", "old-password-123", first_name="Ann")

    def request_link(self, email="ann@example.com"):
        self.client.post(reverse("password_reset"), {"email": email})
        return re.search(r"https?://testserver(/login/reset/\S+)", mail.outbox[0].body).group(1)

    def test_login_page_links_to_the_reset_page(self):
        self.assertContains(self.client.get(reverse("login")), reverse("password_reset"))

    def test_reset_pages_load(self):
        for name in ["password_reset", "password_reset_done", "password_reset_complete"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_known_email_gets_a_reset_link(self):
        r = self.client.post(reverse("password_reset"), {"email": "ann@example.com"})
        self.assertRedirects(r, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ann@example.com"])
        self.assertIn("/login/reset/", mail.outbox[0].body)

    def test_unknown_email_looks_the_same_but_sends_nothing(self):
        r = self.client.post(reverse("password_reset"), {"email": "nobody@example.com"})
        self.assertRedirects(r, reverse("password_reset_done"))  # does not reveal which emails have accounts
        self.assertEqual(len(mail.outbox), 0)

    def test_full_flow_sets_a_new_password_that_works(self):
        link = self.request_link()
        r = self.client.get(link, follow=True)               # Django swaps the token for a session value
        self.assertContains(r, "Choose a new")
        set_url = r.redirect_chain[-1][0]
        r = self.client.post(set_url, {"new_password1": "brand-new-pass-987", "new_password2": "brand-new-pass-987"})
        self.assertRedirects(r, reverse("password_reset_complete"))
        self.client.logout()
        self.assertTrue(self.client.login(username="ann@example.com", password="brand-new-pass-987"))

    def test_mismatched_passwords_are_rejected(self):
        link = self.request_link()
        set_url = self.client.get(link, follow=True).redirect_chain[-1][0]
        r = self.client.post(set_url, {"new_password1": "brand-new-pass-987", "new_password2": "different-pass-123"})
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("old-password-123"))

    def test_a_link_cannot_be_reused(self):
        link = self.request_link()
        set_url = self.client.get(link, follow=True).redirect_chain[-1][0]
        self.client.post(set_url, {"new_password1": "brand-new-pass-987", "new_password2": "brand-new-pass-987"})
        self.assertContains(self.client.get(link), "has expired")

    def test_bad_link_shows_the_expired_message(self):
        self.assertContains(self.client.get("/login/reset/bad/token/"), "has expired")


class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("s@example.com", "s@example.com", "safe-password-123")

    def attempt(self, password, email="s@example.com"):
        return self.client.post(reverse("login"), {"email": email, "password": password})

    def test_five_wrong_passwords_pause_logins_even_for_the_right_password(self):
        for _ in range(5):
            self.assertEqual(self.attempt("wrong").status_code, 200)
        r = self.attempt("safe-password-123")
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, "Too many unsuccessful attempts", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_a_successful_login_resets_the_counter(self):
        for _ in range(4):
            self.attempt("wrong")
        self.assertRedirects(self.attempt("safe-password-123"), reverse("home"))
        self.client.logout()
        for _ in range(4):
            self.assertEqual(self.attempt("wrong").status_code, 200)  # still allowed: the count started over

    def test_other_accounts_are_not_affected(self):
        User.objects.create_user("t@example.com", "t@example.com", "another-pass-456")
        for _ in range(5):
            self.attempt("wrong")
        self.assertRedirects(self.attempt("another-pass-456", email="t@example.com"), reverse("home"))

