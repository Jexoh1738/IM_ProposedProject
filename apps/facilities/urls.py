from django.urls import path

from . import views

urlpatterns = [
    path("", views.facility_list, name="facility_list"),
    path("saved/", views.saved_facilities, name="saved_facilities"),
    path("<int:facility_id>/save/", views.facility_save_toggle, name="facility_save_toggle"),
    path("appointments/", views.appointment_book, name="appointment_book"),
    path("appointments/mine/", views.appointment_list, name="appointment_list"),
    path("appointments/<int:appointment_id>/cancel/", views.appointment_cancel, name="appointment_cancel"),
    path("appointments/<int:appointment_id>/outcome/", views.appointment_outcome, name="appointment_outcome"),
]
