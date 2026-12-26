from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.db import connection

from modules.bookings.models import Booking
from modules.catalog.services import ensure_initial_rooms
from modules.identity.services import ensure_initial_admin
from modules.reviews.models import Review


class PageElements(HTMLParser):
    def __init__(self, response):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.feed(response.content.decode(response.charset))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def attrs(self, tag):
        return [attrs for name, attrs in self.elements if name == tag]


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class HttpScenarioCase(TestCase):
    password = "Pass1234"

    @classmethod
    def setUpClass(cls):
        name = str(connection.settings_dict["NAME"])
        if name != ":memory:" and "mode=memory" not in name:
            raise RuntimeError("Сквозные проверки разрешены только на SQLite в памяти.")
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        cls.rooms = list(ensure_initial_rooms())
        cls.admin = ensure_initial_admin()
        user_model = get_user_model()
        cls.owner = user_model.objects.create_user(
            username="Owner123", password=cls.password, full_name="Владелец заявки",
            phone="123", email="owner@example.test",
        )
        cls.other = user_model.objects.create_user(
            username="Other123", password=cls.password, full_name="Другой пользователь",
            phone="456", email="other@example.test",
        )

    @staticmethod
    def browser():
        return Client(enforce_csrf_checks=True, HTTP_HOST="localhost")

    def csrf(self, client, page):
        response = client.get(page)
        self.assertEqual(response.status_code, 200)
        tokens = [attrs["value"] for attrs in PageElements(response).attrs("input")
                  if attrs.get("name") == "csrfmiddlewaretoken"]
        self.assertTrue(tokens, f"Нет CSRF-поля на {page}")
        return tokens[0]

    def post(self, client, url, data, *, page, follow=False):
        token = self.csrf(client, page)
        return client.post(url, {**data, "csrfmiddlewaretoken": token}, follow=follow)

    def login(self, username="Owner123", password=None):
        client = self.browser()
        response = self.post(client, "/login/", {
            "username": username, "password": password or self.password,
        }, page="/login/")
        expected = "/control/bookings/" if username == "Admin2026" else "/account/"
        self.assertRedirects(response, expected, fetch_redirect_response=False)
        return client

    def administrator(self):
        return self.login("Admin2026", "Admin2026")

    def booking_data(self, **changes):
        return {"room": str(self.rooms[0].pk), "seminar_date": "26.12.2026",
                "seminar_time": "14:35", "payment_method": "cash", **changes}

    def book(self, client, **changes):
        before = set(Booking.objects.values_list("pk", flat=True))
        response = self.post(client, "/bookings/new/", self.booking_data(**changes),
                             page="/bookings/new/")
        self.assertRedirects(response, "/account/", fetch_redirect_response=False)
        created = Booking.objects.exclude(pk__in=before)
        self.assertEqual(created.count(), 1)
        return created.get()

    def change(self, admin, booking, status, *, follow=True):
        return self.post(admin, f"/control/bookings/{booking.pk}/status/",
                         {"status": status}, page="/control/bookings/", follow=follow)

    def review(self, client, booking, text, *, follow=True, **extra):
        return self.post(client, f"/bookings/{booking.pk}/review/",
                         {"text": text, **extra}, page="/account/", follow=follow)

    def state(self):
        return {
            "bookings": list(Booking.objects.order_by("pk").values()),
            "reviews": list(Review.objects.order_by("pk").values()),
        }

    def assert_notice(self, response, level):
        self.assertEqual(response.status_code, 200)
        messages = list(response.context["messages"])
        self.assertTrue(messages)
        self.assertTrue(any(message.tags == level for message in messages))
        if level == "error":
            self.assertFalse(any(message.tags == "success" for message in messages))
        notices = [attrs for _, attrs in PageElements(response).elements if "data-toast" in attrs]
        self.assertTrue(any(level in attrs.get("class", "").split() for attrs in notices))

    def assert_form_error(self, response, field):
        self.assertEqual(response.status_code, 200)
        errors = response.context["form"].errors
        self.assertIn(field, errors)
        self.assertContains(response, "errorlist")
        for error in errors[field]:
            self.assertContains(response, error)
