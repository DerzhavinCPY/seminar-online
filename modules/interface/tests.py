from datetime import date, time

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from modules.bookings.services import change_status, create as create_booking
from modules.catalog.services import ensure_initial_rooms
from modules.reviews.services import create as create_review


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user(username="Owner123", password="password123", full_name="Владелец заявки", phone="123", email="owner@example.test")
        cls.other = users.create_user(username="Other123", password="password123", full_name="Другой пользователь", phone="456", email="other@example.test")
        cls.admin = users.create_user(username="Staff123", password="password123", full_name="Администратор", phone="789", email="staff@example.test", is_staff=True)
        cls.room = ensure_initial_rooms().first()

    def booking(self, user=None):
        return create_booking(user or self.owner, self.room.pk, date(2026, 12, 26), time(14, 30), "cash")

    def account(self):
        return self.client.get(reverse("interface:account"))

    def test_anonymous_redirect_and_empty_account(self):
        response = self.account()
        self.assertRedirects(response, reverse("identity:login") + "?next=/account/", fetch_redirect_response=False)
        self.client.force_login(self.owner)
        response = self.account()
        self.assertContains(response, "У вас пока нет заявок")
        self.assertContains(response, 'data-slide role="group"', count=4)
        self.assertContains(response, 'width="1000" height="600"', count=4)
        self.assertContains(response, reverse("bookings:new"))
        self.assertContains(response, '<title>Личный кабинет · Семинар.Онлайн</title>')
        self.assertNotContains(response, reverse("bookings:control"))
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_own_bookings_only_and_no_review_before_change(self):
        own = self.booking()
        foreign = self.booking(self.other)
        change_status(self.admin, foreign.pk, "scheduled")
        create_review(self.other, foreign.pk, "Чужой отзыв")
        self.client.force_login(self.owner)
        response = self.account()
        self.assertEqual([card["booking"].pk for card in response.context["booking_cards"]], [own.pk])
        self.assertContains(response, "26.12.2026")
        self.assertContains(response, "14:30")
        self.assertContains(response, "Наличные")
        self.assertContains(response, "Новая")
        self.assertNotContains(response, "Чужой отзыв")
        self.assertNotContains(response, reverse("reviews:create", args=[own.pk]))
        self.assertNotContains(response, 'name="text"')

    def test_noop_status_does_not_open_review(self):
        booking = self.booking()
        change_status(self.admin, booking.pk, "new")
        self.client.force_login(self.owner)
        response = self.account()
        self.assertFalse(response.context["booking_cards"][0]["can_review"])
        self.assertNotContains(response, 'name="text"')

    def test_multiple_reviews_escaped_and_permission_persists(self):
        booking = self.booking()
        change_status(self.admin, booking.pk, "scheduled")
        create_review(self.owner, booking.pk, "<script>alert(1)</script>")
        create_review(self.owner, booking.pk, "Второй отзыв")
        change_status(self.admin, booking.pk, "completed")
        self.client.force_login(self.owner)
        response = self.account()
        card = response.context["booking_cards"][0]
        self.assertTrue(card["can_review"])
        self.assertEqual(len(card["reviews"]), 2)
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "Второй отзыв")
        self.assertContains(response, "Семинар завершен")
        self.assertContains(response, reverse("reviews:create", args=[booking.pk]))

    def test_form_ids_unique_and_post_saves_review_with_notice(self):
        first, second = self.booking(), self.booking()
        for booking in (first, second):
            change_status(self.admin, booking.pk, "scheduled")
        self.client.force_login(self.owner)
        response = self.account()
        for booking in (first, second):
            self.assertContains(response, f'id="review-{booking.pk}-text"', count=1)
        response = self.client.post(reverse("reviews:create", args=[first.pk]), {"text": "Удобно"}, follow=True)
        self.assertContains(response, "Удобно")
        self.assertContains(response, "Отзыв сохранён.")
        self.assertContains(response, "data-toast-close")
        self.assertContains(response, 'role="status"')

    def test_invalid_review_shows_alert_and_no_success(self):
        booking = self.booking()
        change_status(self.admin, booking.pk, "scheduled")
        self.client.force_login(self.owner)
        response = self.client.post(reverse("reviews:create", args=[booking.pk]), {"text": " "}, follow=True)
        self.assertContains(response, 'role="alert"')
        self.assertContains(response, "Введите непустой отзыв")
        self.assertNotContains(response, "Отзыв сохранён.")

    def test_review_form_protected_by_csrf(self):
        booking = self.booking()
        change_status(self.admin, booking.pk, "scheduled")
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        url = reverse("reviews:create", args=[booking.pk])
        self.assertEqual(client.post(url, {"text": "Отзыв"}).status_code, 403)
        response = client.get(reverse("interface:account"))
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        response = client.post(url, {"text": "Отзыв", "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertEqual(response.status_code, 302)

    def test_shared_templates_and_admin_navigation(self):
        for route in ("identity:login", "identity:register"):
            self.assertContains(self.client.get(reverse(route)), "interface/css/site.css")
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("bookings:new")), "interface/js/site.js")
        self.assertEqual(self.client.post(reverse("interface:account")).status_code, 405)
        self.client.force_login(self.admin)
        self.assertContains(self.account(), reverse("bookings:control"))
        self.assertContains(self.client.get(reverse("bookings:control")), "Управление заявками")
