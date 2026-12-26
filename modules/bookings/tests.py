from datetime import date, time
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from modules.catalog.models import RoomOption
from . import services, queries
from .forms import BookingForm
from .models import Booking


class BookingTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="User123", password="password123")
        self.other = User.objects.create_user(username="Other123", password="password123")
        self.admin = User.objects.create_user(username="Admin123", password="password123", is_staff=True)
        self.room = RoomOption.objects.create(code="hall", name="зал")
        self.booking = services.create(self.user, self.room.pk, date(2000, 1, 1), time(12), "cash")

    def test_owner_and_default_status(self):
        self.assertEqual(self.booking.status, "new")
        self.assertIsNone(self.booking.first_admin_status_change_at)
        self.assertEqual(list(queries.list_own(self.user)), [self.booking])
        self.assertFalse(queries.list_own(self.other).exists())
        with self.assertRaises(PermissionDenied):
            queries.list_all(self.user)

    def test_actual_status_change_only(self):
        services.change_status(self.admin, self.booking.pk, "new")
        self.assertFalse(services.review_eligibility(self.user, self.booking.pk))
        for value in ("scheduled", "completed"):
            booking = services.change_status(self.admin, self.booking.pk, value)
            first = booking.first_admin_status_change_at
            self.assertIsNotNone(first)
            self.assertTrue(services.review_eligibility(self.user, booking.pk))
            self.assertFalse(services.review_eligibility(self.other, booking.pk))
        services.change_status(self.admin, self.booking.pk, "new")
        self.booking.refresh_from_db()
        self.assertEqual(first, self.booking.first_admin_status_change_at)

    def test_rejected_status_leaves_data_intact(self):
        for user, value, error in ((self.user, "scheduled", PermissionDenied),
                                   (self.admin, "unknown", ValidationError)):
            with self.assertRaises(error):
                services.change_status(user, self.booking.pk, value)
        self.admin.is_active = False
        with self.assertRaises(PermissionDenied):
            services.change_status(self.admin, self.booking.pk, "scheduled")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "new")
        self.assertIsNone(self.booking.first_admin_status_change_at)

    def test_date_time_and_invalid_creation(self):
        data = {"room": self.room.pk, "seminar_date": "01.01.2000", "seminar_time": "12:30", "payment_method": "card"}
        self.assertTrue(BookingForm(data).is_valid())
        for key, value in (("seminar_date", "31.02.2026"), ("seminar_time", "25:90"), ("payment_method", "other")):
            self.assertFalse(BookingForm({**data, key: value}).is_valid())
        before = Booking.objects.count()
        with self.assertRaises(ValidationError):
            services.create(self.user, self.room.pk, date(2000, 1, 1), time(12), "other")
        self.assertEqual(before, Booking.objects.count())

    def test_filters_sort_and_rights(self):
        self.assertEqual(queries.list_all(self.admin, room_id=self.room.pk, seminar_date=date(2000, 1, 1)).count(), 1)
        self.assertFalse(queries.list_all(self.admin, status="completed").exists())
        with self.assertRaises(ValidationError):
            queries.list_all(self.admin, sort="user__password")

    def test_http_permissions_csrf_and_post_only(self):
        url = reverse("bookings:status", args=[self.booking.pk])
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url, {"status": "scheduled"}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(url, {"status": "scheduled"}).status_code, 403)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "new")

    @override_settings(TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates", "OPTIONS": {"loaders": [
        ("django.template.loaders.locmem.Loader", {"interface/base.html": "{% block content %}{% endblock %}"}),
        "django.template.loaders.app_directories.Loader"]}}])
    def test_control_filters_pagination_and_render(self):
        for _ in range(11):
            services.create(self.other, self.room.pk, date(2000, 1, 1), time(12), "card")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("bookings:control"), {"status": "new", "room": self.room.pk, "sort": "seminar_date", "page": "2"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["bookings"]), 2)
        self.assertContains(response, "status=new")
        self.assertContains(response, "sort=seminar_date")
        invalid = self.client.get(reverse("bookings:control"), {"sort": "user__password"})
        self.assertEqual(invalid.status_code, 200)
        self.assertEqual(invalid.context["page_obj"].paginator.count, 0)

    def test_anonymous_post_cannot_write(self):
        before = Booking.objects.count()
        self.assertEqual(self.client.post(reverse("bookings:new"), {}).status_code, 302)
        self.assertEqual(Booking.objects.count(), before)
