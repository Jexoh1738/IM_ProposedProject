from datetime import date, datetime, time, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.facilities.models import Appointment, Facility
from apps.surveys.models import Survey, SurveyResponse

from .models import UserPreference
from .reminders import CLINIC_TIMEZONE, home_reminders


def at(y, m, d, hh=10, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=CLINIC_TIMEZONE)


class ReminderTests(TestCase):
    # Dec 1 2026 is a Tuesday
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")
        self.survey = Survey.objects.create(title="Weekly", kind="weekly")
        self.clinic = Facility.objects.create(name="Test Clinic", address="1 St", city="Cebu",
                                              latitude="10.3", longitude="123.9", hours="Mon-Fri, 8:00 AM - 5:00 PM")
        self.prefs, _ = UserPreference.objects.get_or_create(user=self.user)

    def texts(self, now):
        return [r["text"] for r in home_reminders(self.user, now=now)]

    def appointment(self, day, hh, mm=0):
        return Appointment.objects.create(user=self.user, facility=self.clinic,
                                          appointment_date=day, appointment_time=time(hh, mm))

    # ---- weekly check-in reminder
    def test_weekly_reminder_waits_for_the_chosen_day(self):
        self.prefs.reminder_day = 2  # Wednesday
        self.prefs.save()
        self.assertEqual(self.texts(at(2026, 12, 1)), [])                       # Tuesday: too early
        self.assertEqual(self.texts(at(2026, 12, 2)), ["It's Wednesday. Time for your weekly check-in."])
        self.assertEqual(self.texts(at(2026, 12, 4)), ["You haven't done this week's check-in yet."])  # Friday

    def test_weekly_reminder_stops_once_checked_in_this_week(self):
        SurveyResponse.objects.create(user=self.user, survey=self.survey, week_start=date(2026, 11, 30))
        self.assertEqual(self.texts(at(2026, 12, 2)), [])

    def test_last_weeks_checkin_does_not_silence_this_weeks_reminder(self):
        SurveyResponse.objects.create(user=self.user, survey=self.survey, week_start=date(2026, 11, 23))
        self.assertEqual(len(self.texts(at(2026, 12, 1))), 1)  # default day Monday, now Tuesday

    def test_weekly_reminder_can_be_switched_off(self):
        self.prefs.weekly_reminder = False
        self.prefs.save()
        self.assertEqual(self.texts(at(2026, 12, 1)), [])

    def test_reminder_day_sunday_stays_quiet_until_sunday(self):
        self.prefs.reminder_day = 6
        self.prefs.save()
        self.assertEqual(self.texts(at(2026, 12, 5)), [])  # Saturday
        self.assertEqual(len(self.texts(at(2026, 12, 6))), 1)

    # ---- appointment reminder
    def quiet_checkin(self):
        SurveyResponse.objects.create(user=self.user, survey=self.survey, week_start=date(2026, 11, 30))

    def test_appointment_tomorrow_and_today(self):
        self.quiet_checkin()
        self.appointment(date(2026, 12, 2), 9)
        self.assertEqual(self.texts(at(2026, 12, 1)),
                         ["Reminder: you have an appointment tomorrow at 9:00 AM, Test Clinic."])
        self.assertEqual(self.texts(at(2026, 12, 2, 8, 0)),
                         ["Reminder: you have an appointment today at 9:00 AM, Test Clinic."])

    def test_past_or_distant_appointments_are_not_reminded(self):
        self.quiet_checkin()
        self.appointment(date(2026, 12, 2), 9)
        self.assertEqual(self.texts(at(2026, 12, 2, 9, 30)), [])        # already started
        Appointment.objects.update(outcome="attended")                 # answered, so no follow-up prompt either
        self.appointment(date(2026, 12, 9), 9)
        self.assertEqual(self.texts(at(2026, 12, 5)), [])               # a week away

    def test_soonest_appointment_wins(self):
        self.quiet_checkin()
        self.appointment(date(2026, 12, 2), 15)
        self.appointment(date(2026, 12, 2), 9)
        self.assertIn("9:00 AM", self.texts(at(2026, 12, 1))[0])

    def test_appointment_reminder_can_be_switched_off(self):
        self.quiet_checkin()
        self.prefs.appointment_reminders = False
        self.prefs.save()
        self.appointment(date(2026, 12, 2), 9)
        self.assertEqual(self.texts(at(2026, 12, 1)), [])

    def test_other_users_appointments_are_ignored(self):
        self.quiet_checkin()
        other = User.objects.create_user("b@x.y", "b@x.y", "pw12345678")
        Appointment.objects.create(user=other, facility=self.clinic,
                                   appointment_date=date(2026, 12, 2), appointment_time=time(9))
        self.assertEqual(self.texts(at(2026, 12, 1)), [])

    def test_a_user_without_saved_preferences_gets_the_defaults(self):
        newcomer = User.objects.create_user("c@x.y", "c@x.y", "pw12345678")
        self.assertFalse(UserPreference.objects.filter(user=newcomer).exists())
        self.assertEqual(len(home_reminders(newcomer, now=at(2026, 12, 1))), 1)  # weekly on, Monday default
        self.assertTrue(UserPreference.objects.filter(user=newcomer).exists())


class HomeAndSettingsPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a@x.y", "a@x.y", "pw12345678", first_name="Ann", last_name="Lee")

    def test_home_shows_reminder_until_checked_in_and_respects_the_switch(self):
        self.client.force_login(self.user)
        # reminder day = every day from Monday on, so any weekday today shows it
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("reminder-list", html)
        self.assertIn(reverse("user_settings"), html)
        prefs = UserPreference.objects.get(user=self.user)
        prefs.weekly_reminder = False
        prefs.save()
        self.assertNotIn("reminder-list", self.client.get(reverse("home")).content.decode())

    def test_visitors_see_no_reminders(self):
        self.assertNotIn("reminder-list", self.client.get(reverse("home")).content.decode())

    def test_settings_preferences_link_is_a_tab(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("user_settings")).content.decode()
        self.assertIn('data-tab="preferences"', html)
        self.assertIn('class="preferences-card settings-panel" id="preferences"', html)
        self.assertIn("settings.js", html)
