import re

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .helplines import EMERGENCY, HELPLINES


def digits(text):
    return re.sub(r"\D", "", text)


class HelplineDataTests(TestCase):
    """The numbers are safety-critical, so a typo between what is shown and what is dialled must fail loudly."""

    def all_numbers(self):
        yield EMERGENCY["display"], EMERGENCY["tel"]
        for line in HELPLINES:
            for n in line["numbers"]:
                yield n["display"], n["tel"]

    def test_dialled_number_matches_displayed_number(self):
        for display, tel in self.all_numbers():
            expected = "0" + tel[3:] if tel.startswith("+63") else tel
            self.assertEqual(digits(display), expected, f"{display} dials {tel}")

    def test_numbers_are_well_formed(self):
        for display, tel in self.all_numbers():
            self.assertRegex(tel, r"^(\+63\d{10}|0\d{9}|\d{3,4}|1800\d{8})$", tel)

    def test_no_duplicates_and_each_line_has_numbers_and_hours(self):
        tels = [t for _, t in self.all_numbers()]
        self.assertEqual(len(tels), len(set(tels)))
        for line in HELPLINES:
            self.assertTrue(line["numbers"], line["name"])
            self.assertTrue(line["hours"], line["name"])

    def test_the_cebu_line_comes_first_and_911_is_the_emergency_number(self):
        self.assertEqual(HELPLINES[0]["name"], "Tawag Paglaum-Centro Bisaya")
        self.assertEqual(EMERGENCY["tel"], "911")


class HelpPageTests(TestCase):
    def test_help_is_public_and_shows_every_number_as_a_call_link(self):
        r = self.client.get(reverse("help_now"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('href="tel:911"', html)
        for line in HELPLINES:
            self.assertIn(line["name"], html)
            for n in line["numbers"]:
                self.assertIn(f'href="tel:{n["tel"]}"', html)
        self.assertIn("quick-exit", html)
        self.assertIn("Numbers last checked", html)

    def test_help_works_when_logged_in_too(self):
        user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("help_now")).status_code, 200)


class LegalPagesTests(TestCase):
    def test_privacy_and_terms_are_public(self):
        self.assertContains(self.client.get(reverse("privacy")), "The short version")
        self.assertContains(self.client.get(reverse("terms")), "not a medical service")

    @override_settings(PRIVACY_CONTACT_EMAIL="privacy@example.org")
    def test_contact_address_is_shown_when_set(self):
        self.assertContains(self.client.get(reverse("privacy")), "mailto:privacy@example.org")

    @override_settings(PRIVACY_CONTACT_EMAIL="")
    def test_contact_line_is_hidden_when_not_set(self):
        self.assertNotContains(self.client.get(reverse("privacy")), "mailto:")

    def test_privacy_notice_describes_the_real_rights(self):
        html = self.client.get(reverse("privacy")).content.decode()
        for phrase in ("Download my data", "Delete my account", "National Privacy Commission"):
            self.assertIn(phrase, html)


class FooterTests(TestCase):
    def test_footer_links_on_ordinary_pages(self):
        for name in ("login", "register", "facility_list", "privacy"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn(reverse("help_now"), html, name)
            self.assertIn("legal-footer", html, name)

    def test_landing_page_has_the_links_once(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertEqual(html.count("Need help now?"), 1)
        self.assertNotIn("legal-footer", html)

    def test_phone_menu_links_to_help_and_privacy(self):
        user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.client.force_login(user)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn(">Get help now<", html)
        self.assertIn(reverse("user_settings") + "#privacy", html)
