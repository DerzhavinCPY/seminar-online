from django.core.exceptions import PermissionDenied, ValidationError
from django.test import Client
from django.urls import reverse
from modules.bookings.tests import BookingTests
from modules.bookings import services as bookings
from . import services, queries
from .models import Review


class ReviewTests(BookingTests):
    def test_eligibility_and_repeated_reviews(self):
        with self.assertRaises(PermissionDenied):
            services.create(self.user, self.booking.pk, "Отзыв")
        bookings.change_status(self.admin, self.booking.pk, "scheduled")
        for text in ("Первый отзыв", "Второй отзыв"):
            services.create(self.user, self.booking.pk, text)
        self.assertEqual(queries.list_for_own_bookings(self.user).count(), 2)
        self.assertFalse(queries.list_for_own_bookings(self.other).exists())

    def test_refusals_do_not_write(self):
        bookings.change_status(self.admin, self.booking.pk, "completed")
        self.booking.refresh_from_db()
        timestamp = self.booking.first_admin_status_change_at
        for text in ("", "   ", "x" * 4001):
            with self.assertRaises(ValidationError):
                services.create(self.user, self.booking.pk, text)
        with self.assertRaises(PermissionDenied):
            services.create(self.other, self.booking.pk, "Чужая заявка")
        self.assertEqual(Review.objects.count(), 0)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, "completed")
        self.assertEqual(timestamp, self.booking.first_admin_status_change_at)

    def test_review_csrf_and_foreign_post(self):
        bookings.change_status(self.admin, self.booking.pk, "scheduled")
        url = reverse("reviews:create", args=[self.booking.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url, {"text": "Чужая заявка"}).status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(url, {"text": "Отзыв"}).status_code, 403)
        self.assertEqual(Review.objects.count(), 0)
