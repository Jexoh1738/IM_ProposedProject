from django.urls import path
from . import views

urlpatterns = [
    path("", views.settings, name="user_settings"),
    path("export/", views.export_data, name="export_my_data"),
    path("delete/", views.delete_account, name="delete_my_account"),
    path("privacy/accept/", views.accept_privacy, name="accept_privacy"),
]
