from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.user_settings.models import UserPreference


def register(request):
    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        if not all([first_name, last_name, email, password]):
            messages.error(request, "Please complete every field.")
        elif request.POST.get("privacy_consent") != "on":
            messages.error(request, "Please confirm that you have read the Privacy Notice and Terms of Use.")
        elif len(password) < 8:
            messages.error(request, "Your password must contain at least 8 characters.")
        elif User.objects.filter(username=email).exists():
            messages.error(request, "An account with this email already exists.")
        else:
            candidate = User(username=email, email=email, first_name=first_name, last_name=last_name)
            try:
                validate_password(password, candidate)  # Django's rules: not too common, not all digits, not like your details
            except ValidationError as exc:
                for message in exc.messages:
                    messages.error(request, message)
            else:
                new_user = User.objects.create_user(username=email, email=email, password=password,
                                                    first_name=first_name, last_name=last_name)
                UserPreference.objects.update_or_create(user=new_user, defaults={"privacy_consent_at": timezone.now()})
                messages.success(request, "Account created. You can now log in.")
                return redirect("login")
    return render(request, "register/register.html")
