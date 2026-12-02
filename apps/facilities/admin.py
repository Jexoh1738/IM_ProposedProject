from django import forms
from django.contrib import admin

from .models import SavedFacility, Appointment, CheckupVisit, Facility
from .views import HOURS_EXAMPLE, parse_hours


class FacilityAdminForm(forms.ModelForm):
    class Meta:
        model = Facility
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hours"].help_text = (
            f"Used to build the bookable days and times. Format: '{HOURS_EXAMPLE}'. "
            "Days can be a range (Mon-Fri), a list (Mon, Wed, Fri), one day (Sat) or Daily. "
            "For a lunch break add two windows: 'Mon-Fri, 8:00 AM - 12:00 PM, 1:00 PM - 5:00 PM'."
        )

    def clean_hours(self):
        hours = self.cleaned_data.get("hours", "").strip()
        if hours and not parse_hours(hours)[1]:
            raise forms.ValidationError(
                f"We could not read these hours, so nobody could book this clinic. Try: {HOURS_EXAMPLE}"
            )
        return hours


@admin.register(Facility)
class FacilityAdmin(admin.ModelAdmin):
    form = FacilityAdminForm
    list_display = ("name", "city", "is_free", "is_open")
    list_filter = ("city", "is_free", "is_open", "categories")
    search_fields = ("name", "address", "city")
    filter_horizontal = ("categories",)


admin.site.register(CheckupVisit)
admin.site.register(Appointment)
admin.site.register(SavedFacility)
