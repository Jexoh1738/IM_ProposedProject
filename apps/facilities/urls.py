from django.urls import path

from . import views

urlpatterns = [
    path("", views.facility_list, name="facility_list"),
    path("appointments/", views.appointment_book, name="appointment_book"),
    path("appointments/mine/", views.appointment_list, name="appointment_list"),
    path("appointments/<int:appointment_id>/cancel/", views.appointment_cancel, name="appointment_cancel"),
]
