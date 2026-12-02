import hashlib

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST


MAX_FAILED_LOGINS = 5      # wrong attempts allowed ...
LOCKOUT_SECONDS = 15 * 60  # ... within this window, then logging in is paused


def _throttle_key(request, email):
    """One counter per (IP address, email) so one person can't lock another person out from elsewhere."""
    who = f"{request.META.get('REMOTE_ADDR', '')}|{email}"
    return "login-fail:" + hashlib.sha256(who.encode()).hexdigest()


def login_view(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        key = _throttle_key(request, email)
        if cache.get(key, 0) >= MAX_FAILED_LOGINS:
            messages.error(request, "Too many unsuccessful attempts. Please wait 15 minutes, or reset your password.")
            return render(request, "login/login.html", status=429)
        user = authenticate(request, username=email, password=request.POST.get("password", ""))
        if user is not None:
            cache.delete(key)
            login(request, user)
            messages.success(request, "Welcome back! You are now logged in.")
            return redirect("home")
        cache.add(key, 0, LOCKOUT_SECONDS)  # starts the window on the first failure
        cache.incr(key)
        messages.error(request, "We could not find an account with those details.")
    return render(request, "login/login.html")


@require_POST
def logout_view(request):
    """Log the user out. POST only (CSRF-protected) so a link or image can't log someone out."""
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("home")
