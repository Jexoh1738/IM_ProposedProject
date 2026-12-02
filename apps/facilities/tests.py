from datetime import time

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .admin import FacilityAdminForm
from .models import Appointment, Facility, SavedFacility
from .views import available_slots, parse_hours


def make_facility(hours="Mon-Fri, 8:00 AM - 5:00 PM", name="Test Clinic"):
    return Facility.objects.create(name=name, address="1 Test St", city="Cebu City",
                                   latitude="10.3", longitude="123.9", hours=hours)


class ParseHoursTests(TestCase):
    def test_understood_formats(self):
        cases = {
            "Mon-Fri, 8:00 AM - 5:00 PM": ({0, 1, 2, 3, 4}, [(time(8), time(17))]),
            "Mon-Sat, 8:00 AM - 4:00 PM": ({0, 1, 2, 3, 4, 5}, [(time(8), time(16))]),
            "Sat, 9:00 AM - 12:00 PM": ({5}, [(time(9), time(12))]),                    # used to crash
            "Mon, Wed, Fri, 9:00 AM - 3:00 PM": ({0, 2, 4}, [(time(9), time(15))]),     # used to crash
            "Mon-Fri 8:00 AM - 5:00 PM": ({0, 1, 2, 3, 4}, [(time(8), time(17))]),      # no comma
            "Mon-Fri, 8 AM - 5 PM": ({0, 1, 2, 3, 4}, [(time(8), time(17))]),
            "Mon-Fri, 8:00 AM \u2013 5:00 PM": ({0, 1, 2, 3, 4}, [(time(8), time(17))]),  # en dash
            "Daily, 8:00 AM - 5:00 PM": (set(range(7)), [(time(8), time(17))]),
            "Fri-Mon, 9:00 AM - 1:00 PM": ({4, 5, 6, 0}, [(time(9), time(13))]),        # wraps the week
            "Tuesday to Thursday, 12:00 PM - 6:00 PM": ({1, 2, 3}, [(time(12), time(18))]),
            "Mon-Fri, 8:00 AM - 12:00 PM, 1:00 PM - 5:00 PM":
                ({0, 1, 2, 3, 4}, [(time(8), time(12)), (time(13), time(17))]),         # lunch break
        }
        for text, expected in cases.items():
            self.assertEqual(parse_hours(text), expected, text)

    def test_unreadable_hours_never_crash(self):
        for text in ["", None, "Call us", "Mon-Fri", "8:00 AM - 5:00 PM", "Mon-Fri, 5:00 PM - 8:00 AM"]:
            self.assertEqual(parse_hours(text), (set(), []), text)


class AvailableSlotsTests(TestCase):
    def test_slots_are_30_minutes_future_only_and_on_open_days(self):
        slots = available_slots(make_facility())
        self.assertTrue(slots)
        for day, choices in slots.items():
            self.assertLess(day.weekday(), 5)                       # Mon-Fri only
            times = [t for t, _ in choices]
            self.assertEqual(times, sorted(times))
            self.assertTrue(all(time(8) <= t <= time(16, 30) for t in times))

    def test_lunch_break_has_no_slots(self):
        slots = available_slots(make_facility("Daily, 8:00 AM - 9:00 AM, 1:00 PM - 2:00 PM"))
        tomorrow_and_later = list(slots.values())[1]  # a full day (today may be partly past)
        self.assertEqual([t for t, _ in tomorrow_and_later], [time(8), time(8, 30), time(13), time(13, 30)])

    def test_booked_slot_is_removed(self):
        f = make_facility()
        user = User.objects.create_user("a", "a@x.y", "pw")
        day = next(iter(available_slots(f)))
        slot = available_slots(f)[day][0][0]
        Appointment.objects.create(user=user, facility=f, appointment_date=day, appointment_time=slot)
        self.assertNotIn(slot, [t for t, _ in available_slots(f).get(day, [])])

    def test_unreadable_hours_give_no_slots(self):
        self.assertEqual(available_slots(make_facility("Call us")), {})


class BookingViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("b@x.y", "b@x.y", "pw12345678")
        self.f = make_facility()
        self.url = reverse("appointment_book")

    def first_slot(self, facility=None):
        facility = facility or self.f
        day = next(iter(available_slots(facility)))
        return day, available_slots(facility)[day][0][0]

    def book(self, user, facility, day, slot):
        self.client.force_login(user)
        return self.client.post(self.url, {"facility": facility.pk, "day": day.isoformat(), "time": slot.isoformat()})

    def test_login_required(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])

    def test_book_a_slot(self):
        day, slot = self.first_slot()
        self.book(self.user, self.f, day, slot)
        appt = Appointment.objects.get()
        self.assertEqual((appt.user, appt.facility, appt.appointment_date, appt.appointment_time), (self.user, self.f, day, slot))

    def test_taken_slot_cannot_be_booked_again(self):
        day, slot = self.first_slot()
        self.book(self.user, self.f, day, slot)
        self.book(self.other, self.f, day, slot)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_cannot_hold_two_appointments_at_the_same_time(self):
        second = make_facility(name="Second Clinic")
        day, slot = self.first_slot()
        self.book(self.user, self.f, day, slot)
        self.book(self.user, second, day, slot)
        self.assertEqual(Appointment.objects.filter(user=self.user).count(), 1)

    def test_past_and_garbage_input_is_rejected(self):
        self.client.force_login(self.user)
        for day, t in [("2020-01-06", "09:00:00"), ("x", "y"), ("", "")]:
            self.client.post(self.url, {"facility": self.f.pk, "day": day, "time": t})
        self.assertEqual(Appointment.objects.count(), 0)

    def test_single_day_and_list_clinics_load_instead_of_crashing(self):
        for hours in ["Sat, 9:00 AM - 12:00 PM", "Mon, Wed, Fri, 9:00 AM - 3:00 PM", "Call us"]:
            clinic = make_facility(hours, name=hours)
            self.client.force_login(self.user)
            self.assertEqual(self.client.get(self.url, {"facility": clinic.pk}).status_code, 200, hours)

    def test_home_lists_upcoming_appointments(self):
        day, slot = self.first_slot()
        self.book(self.user, self.f, day, slot)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("Your appointments", html)
        self.assertIn(self.f.name, html)


class MyAppointmentsTests(TestCase):
    """The My appointments page and cancelling."""

    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("b@x.y", "b@x.y", "pw12345678")
        self.f = make_facility()
        slots = available_slots(self.f)
        self.day = next(iter(slots))
        self.slot = slots[self.day][0][0]
        self.upcoming = Appointment.objects.create(
            user=self.user, facility=self.f, appointment_date=self.day, appointment_time=self.slot)

    def past(self, user=None):
        return Appointment.objects.create(
            user=user or self.user, facility=self.f, appointment_date="2020-01-06", appointment_time=time(9))

    def test_login_required(self):
        for url in [reverse("appointment_list"), reverse("appointment_cancel", args=[self.upcoming.pk])]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login/", r["Location"])

    def test_page_lists_upcoming_and_past_but_only_my_own(self):
        self.past()
        theirs = Appointment.objects.create(
            user=self.other, facility=make_facility(name="Other Person Clinic"),
            appointment_date=self.day, appointment_time=self.slot)
        self.client.force_login(self.user)
        r = self.client.get(reverse("appointment_list"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(list(r.context["upcoming"]), [self.upcoming])
        self.assertEqual(len(r.context["past"]), 1)
        self.assertNotContains(r, "Other Person Clinic")
        self.assertContains(r, reverse("appointment_cancel", args=[self.upcoming.pk]))
        self.assertNotContains(r, reverse("appointment_cancel", args=[theirs.pk]))

    def test_empty_state(self):
        Appointment.objects.all().delete()
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("appointment_list")), "no upcoming appointments")

    def test_cancel_removes_it_and_frees_the_slot(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("appointment_cancel", args=[self.upcoming.pk]))
        self.assertRedirects(r, reverse("appointment_list"))
        self.assertFalse(Appointment.objects.filter(pk=self.upcoming.pk).exists())
        self.assertIn(self.slot, [t for t, _ in available_slots(self.f).get(self.day, [])])

    def test_cancel_needs_post(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse("appointment_cancel", args=[self.upcoming.pk]))
        self.assertEqual(r.status_code, 405)
        self.assertTrue(Appointment.objects.filter(pk=self.upcoming.pk).exists())

    def test_cannot_cancel_someone_elses_appointment(self):
        self.client.force_login(self.other)
        r = self.client.post(reverse("appointment_cancel", args=[self.upcoming.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertTrue(Appointment.objects.filter(pk=self.upcoming.pk).exists())

    def test_cannot_cancel_a_past_appointment(self):
        old = self.past()
        self.client.force_login(self.user)
        r = self.client.post(reverse("appointment_cancel", args=[old.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertTrue(Appointment.objects.filter(pk=old.pk).exists())


class MobileNavTests(TestCase):
    """The phone tab bar is for signed-in users only."""

    def test_tab_bar_only_for_signed_in_users(self):
        self.assertNotContains(self.client.get(reverse("home")), "mobile-tabs")
        user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.client.force_login(user)
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("mobile-tabs", html)
        for name in ["appointment_list", "profile", "user_settings", "logout"]:
            self.assertIn(reverse(name), html)

    def test_tab_bar_marks_the_current_page(self):
        user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.client.force_login(user)
        html = self.client.get(reverse("appointment_list")).content.decode()
        self.assertIn('class="active" aria-current="page"><span aria-hidden="true">&#9719;</span>Visits', html)


class SavedFacilityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.other = User.objects.create_user("b@x.y", "b@x.y", "pw12345678")
        self.f = make_facility()
        self.toggle = reverse("facility_save_toggle", args=[self.f.pk])

    def test_login_required(self):
        for url in [self.toggle, reverse("saved_facilities")]:
            r = self.client.post(url) if url == self.toggle else self.client.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login/", r["Location"])
        self.assertEqual(SavedFacility.objects.count(), 0)

    def test_toggle_needs_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.toggle).status_code, 405)

    def test_save_then_unsave(self):
        self.client.force_login(self.user)
        self.client.post(self.toggle)
        self.assertTrue(SavedFacility.objects.filter(user=self.user, facility=self.f).exists())
        self.client.post(self.toggle)
        self.assertFalse(SavedFacility.objects.exists())

    def test_saving_twice_never_makes_duplicates(self):
        self.client.force_login(self.user)
        SavedFacility.objects.create(user=self.user, facility=self.f)
        self.assertEqual(SavedFacility.objects.filter(user=self.user, facility=self.f).count(), 1)

    def test_redirects_back_to_a_local_page_only(self):
        self.client.force_login(self.user)
        r = self.client.post(self.toggle, {"next": reverse("saved_facilities")})
        self.assertRedirects(r, reverse("saved_facilities"))
        r = self.client.post(self.toggle, {"next": "https://evil.example/phish"})
        self.assertRedirects(r, reverse("facility_list"))

    def test_saved_page_shows_only_my_places(self):
        SavedFacility.objects.create(user=self.user, facility=self.f)
        SavedFacility.objects.create(user=self.other, facility=make_facility(name="Someone Elses Clinic"))
        self.client.force_login(self.user)
        r = self.client.get(reverse("saved_facilities"))
        self.assertContains(r, self.f.name)
        self.assertNotContains(r, "Someone Elses Clinic")

    def test_saved_page_empty_state(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("saved_facilities")), "not saved any places")

    def test_list_shows_saved_state_and_profile_counts_it(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("facility_list")), "Save</button>")
        SavedFacility.objects.create(user=self.user, facility=self.f)
        self.assertContains(self.client.get(reverse("facility_list")), "Saved</button>")
        self.assertEqual(self.client.get(reverse("profile")).context["saved_count"], 1)

    def test_logged_out_visitors_see_no_save_button(self):
        self.assertNotContains(self.client.get(reverse("facility_list")), "facility-save")


class FacilityAdminFormTests(TestCase):
    def form(self, hours):
        return FacilityAdminForm(data={"name": "X", "address": "a", "city": "c", "latitude": "10", "longitude": "120",
                                       "is_open": True, "is_free": True, "hours": hours})

    def test_readable_hours_are_accepted(self):
        self.assertTrue(self.form("Mon, Wed, Fri, 9:00 AM - 3:00 PM").is_valid())
        self.assertTrue(self.form("").is_valid())  # blank is allowed (clinic just can't be booked)

    def test_unreadable_hours_are_rejected_with_an_example(self):
        form = self.form("whenever we're open")
        self.assertFalse(form.is_valid())
        self.assertIn("Mon-Fri, 8:00 AM - 5:00 PM", form.errors["hours"][0])
