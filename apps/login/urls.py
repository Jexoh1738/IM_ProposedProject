from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    # Password reset: enter email -> "check your inbox" -> link in email -> new password -> done
    path("password-reset/", auth_views.PasswordResetView.as_view(
        template_name="login/password_reset_form.html",
        email_template_name="login/password_reset_email.txt",
        subject_template_name="login/password_reset_subject.txt",
    ), name="password_reset"),
    path("password-reset/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="login/password_reset_done.html",
    ), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="login/password_reset_confirm.html",
    ), name="password_reset_confirm"),
    path("reset/done/", auth_views.PasswordResetCompleteView.as_view(
        template_name="login/password_reset_complete.html",
    ), name="password_reset_complete"),
]
