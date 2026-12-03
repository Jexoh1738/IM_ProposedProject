from django.conf import settings
from django.db import models


class UserPreference(models.Model):
    """Per-user wellbeing preferences, one row per user (created the first time they are needed)."""

    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences")
    weekly_reminder = models.BooleanField(default=True, help_text="Remind me to do my weekly check-in")
    reminder_day = models.PositiveSmallIntegerField(choices=Weekday.choices, default=Weekday.MONDAY)
    appointment_reminders = models.BooleanField(default=True, help_text="Remind me about upcoming appointments")
    privacy_consent_at = models.DateTimeField(null=True, blank=True, help_text="When the person accepted the Privacy Notice")

    def __str__(self):
        return f"Preferences for {self.user}"
