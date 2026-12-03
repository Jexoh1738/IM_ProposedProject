from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import UserPreference
from .privacy import export_user_data

MAX_DELETE_ATTEMPTS = 5          # wrong passwords allowed ...
DELETE_LOCK_SECONDS = 15 * 60    # ... within this window, then deleting is paused


@login_required
def settings(request):
    prefs, _ = UserPreference.objects.get_or_create(user=request.user)

    if request.method == "POST" and request.POST.get("form") == "preferences":
        try:
            day = int(request.POST.get("reminder_day", prefs.reminder_day))
        except ValueError:
            day = prefs.reminder_day
        if day not in UserPreference.Weekday.values:
            day = prefs.reminder_day
        prefs.weekly_reminder = request.POST.get("weekly_reminder") == "on"
        prefs.appointment_reminders = request.POST.get("appointment_reminders") == "on"
        prefs.reminder_day = day
        prefs.save()
        messages.success(request, "Your preferences have been saved.")
        return redirect(f"{request.path}#preferences")

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "").strip().lower()

        if not all([first_name, last_name, email]):
            messages.error(request, "Please complete your name and email address.")
        elif User.objects.exclude(pk=request.user.pk).filter(username=email).exists():
            messages.error(request, "That email address is already in use.")
        else:
            request.user.first_name = first_name
            request.user.last_name = last_name
            request.user.email = email
            request.user.username = email
            request.user.save(update_fields=["first_name", "last_name", "email", "username"])
            messages.success(request, "Your profile settings have been saved.")
            return redirect("user_settings")
    return render(request, "user_settings/settings.html", {
        "prefs": prefs, "weekdays": UserPreference.Weekday.choices,
    })


def _back_to_privacy():
    return redirect(f"{reverse('user_settings')}#privacy")


@login_required
@require_POST
def export_data(request):
    """Download everything Wellspace stores about the signed-in person, as a JSON file."""
    response = JsonResponse(export_user_data(request.user), json_dumps_params={"indent": 2, "ensure_ascii": False})
    response["Content-Disposition"] = f'attachment; filename="wellspace-data-{timezone.localdate():%Y-%m-%d}.json"'
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_POST
def delete_account(request):
    """Permanently delete the account and all of its data (check-ins, appointments, saved places, preferences)."""
    user_id = request.user.pk
    fail_key = f"delete-account-fails:{user_id}"

    if cache.get(fail_key, 0) >= MAX_DELETE_ATTEMPTS:
        messages.error(request, "Too many incorrect passwords. Please try again in 15 minutes.")
        return _back_to_privacy()
    if request.user.is_superuser or request.user.is_staff:
        messages.error(request, "Administrator accounts can't be deleted here. Ask another administrator to remove it in the admin site.")
        return _back_to_privacy()
    if request.POST.get("confirm") != "yes":
        messages.error(request, "Please tick the box to confirm that you want to delete your account.")
        return _back_to_privacy()
    if not request.user.check_password(request.POST.get("password", "")):
        cache.add(fail_key, 0, DELETE_LOCK_SECONDS)
        cache.incr(fail_key)
        messages.error(request, "That password is not correct. Your account was not deleted.")
        return _back_to_privacy()

    cache.delete(fail_key)
    with transaction.atomic():
        logout(request)
        User.objects.filter(pk=user_id).delete()   # cascades to every table that belongs to this person
    messages.success(request, "Your account and all of its data have been deleted.")
    return redirect("home")


@login_required
@require_POST
def accept_privacy(request):
    """Record that the person has read the Privacy Notice (for accounts created before the notice existed)."""
    prefs, _ = UserPreference.objects.get_or_create(user=request.user)
    if prefs.privacy_consent_at is None:
        prefs.privacy_consent_at = timezone.now()
        prefs.save(update_fields=["privacy_consent_at"])
        messages.success(request, "Thanks. We've recorded that you have read the Privacy Notice.")
    return _back_to_privacy()
