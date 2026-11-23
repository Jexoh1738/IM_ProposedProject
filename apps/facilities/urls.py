from django.urls import path
from . import views


urlpatterns = [
    path("", views.search_checkups, name="checkup_search"),
]
