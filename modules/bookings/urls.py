from django.urls import path
from . import views

app_name = "bookings"
urlpatterns = [
    path("bookings/new/", views.new, name="new"),
    path("control/bookings/", views.control, name="control"),
    path("control/bookings/<int:booking_id>/status/", views.status, name="status"),
]
