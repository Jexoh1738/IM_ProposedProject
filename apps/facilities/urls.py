from django.urls import path
from . import views

<<<<<<< HEAD

urlpatterns = [
    path("", views.search_checkups, name="checkup_search"),
=======
urlpatterns = [
    path("", views.facility_list, name="facility_list"),
    path("appointments/", views.appointment_book, name="appointment_book"),
>>>>>>> 07840318fa1b365a6d7e587f5fc4ebed1f36239d
]
