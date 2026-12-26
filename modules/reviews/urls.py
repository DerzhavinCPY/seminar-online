from django.urls import path
from . import views

app_name = "reviews"
urlpatterns = [path("bookings/<int:booking_id>/review/", views.create, name="create")]
