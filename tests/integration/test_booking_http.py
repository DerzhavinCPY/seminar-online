from datetime import date, time

from modules.bookings.models import Booking

from .support import HttpScenarioCase, PageElements


class BookingHttpScenarios(HttpScenarioCase):
    def test_s05_anonymous_get_and_direct_post_cannot_read_or_write(self):
        owner = self.login()
        booking = self.book(owner)
        client = self.browser()
        before = self.state()
        for path in ("/account/", "/bookings/new/", "/control/bookings/"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertRedirects(response, f"/login/?next={path}")
                self.assertNotContains(client.get(response.url), "Заявка №")
        for url, data in (
            ("/bookings/new/", self.booking_data()),
            (f"/bookings/{booking.pk}/review/", {"text": "Без авторизации"}),
            (f"/control/bookings/{booking.pk}/status/", {"status": "completed"}),
        ):
            with self.subTest(url=url):
                response = self.post(client, url, data, page="/login/")
                self.assertRedirects(response, f"/login/?next={url}")
                self.assertEqual(self.state(), before)

    def test_s06_empty_account_contains_navigation_and_four_slider_resources(self):
        client = self.login()
        response = client.get("/account/")
        self.assertContains(response, "У вас пока нет заявок")
        self.assertEqual(Booking.objects.count(), 0)
        elements = PageElements(response)
        self.assertIn("/bookings/new/", [a.get("href") for a in elements.attrs("a")])
        slides = [attrs for attrs in elements.attrs("img") if "/images/slide-" in attrs.get("src", "")]
        self.assertEqual({img["src"] for img in slides},
                         {f"/static/interface/images/slide-{i}.png" for i in range(1, 5)})
        self.assertEqual(len(slides), 4)
        self.assertTrue(all((img.get("width"), img.get("height")) == ("1000", "600") for img in slides))
        buttons = elements.attrs("button")
        self.assertTrue(any("data-slide-prev" in button for button in buttons))
        self.assertTrue(any("data-slide-next" in button for button in buttons))

    def test_s07_room_and_payment_choices_and_saved_local_date_time(self):
        client = self.login()
        response = client.get("/bookings/new/")
        self.assertEqual(response.status_code, 200)
        selects = {attrs.get("name") for attrs in PageElements(response).attrs("select")}
        self.assertTrue({"room", "payment_method"}.issubset(selects))
        for label in ("зал", "аудитория", "конференц-зал", "учебная лаборатория"):
            self.assertContains(response, label)
        self.assertEqual(set(response.context["form"].fields["room"].queryset.values_list("name", flat=True)),
                         {"зал", "аудитория", "конференц-зал", "учебная лаборатория"})
        for index, payment in enumerate(("cash", "card")):
            with self.subTest(payment=payment):
                booking = self.book(client, room=str(self.rooms[index].pk), payment_method=payment,
                                    seminar_date="03.02.2027", seminar_time="00:15")
                booking.refresh_from_db()
                self.assertEqual(booking.user_id, self.owner.pk)
                self.assertEqual(booking.room_id, self.rooms[index].pk)
                self.assertEqual(booking.payment_method, payment)
                self.assertEqual(booking.seminar_date, date(2027, 2, 3))
                self.assertEqual(booking.seminar_time, time(0, 15))
                self.assertEqual(booking.status, "new")
                self.assertIsNone(booking.first_admin_status_change_at)
        response = client.get("/account/")
        for text in ("03.02.2027", "00:15", "Наличные", "Банковская карта", "Новая"):
            self.assertContains(response, text)

    def test_s07_forged_owner_status_and_timestamp_cannot_override_server(self):
        client = self.login()
        booking = self.book(client, user_id=str(self.other.pk), user=str(self.other.pk),
                            room_id=str(self.rooms[3].pk), status="completed",
                            first_admin_status_change_at="2026-01-01T10:00:00Z")
        booking.refresh_from_db()
        self.assertEqual((booking.user_id, booking.room_id, booking.status),
                         (self.owner.pk, self.rooms[0].pk, "new"))
        self.assertIsNone(booking.first_admin_status_change_at)

    def test_s08_invalid_or_missing_booking_values_do_not_create_rows(self):
        client = self.login()
        before = self.state()
        cases = [(field, "") for field in self.booking_data()]
        cases += [("room", "999999"), ("room", "invalid"),
                  ("seminar_date", "31.02.2027"), ("seminar_date", "2027-02-03"),
                  ("seminar_time", "24:01"), ("seminar_time", "14:90"),
                  ("payment_method", "transfer")]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                response = self.post(client, "/bookings/new/", self.booking_data(**{field: value}),
                                     page="/bookings/new/")
                self.assert_form_error(response, field)
                self.assertEqual(self.state(), before)

    def test_s08_past_date_and_same_time_bookings_are_not_hidden_restrictions(self):
        client = self.login()
        one = self.book(client, seminar_date="01.01.2000", seminar_time="12:00")
        two = self.book(client, seminar_date="01.01.2000", seminar_time="12:00")
        self.assertNotEqual(one.pk, two.pk)
        self.assertEqual(Booking.objects.count(), 2)

    def test_s09_accounts_ignore_foreign_query_ids_and_hide_foreign_details(self):
        owner = self.login()
        other = self.login("Other123")
        mine = self.book(owner, seminar_date="03.02.2027")
        theirs = self.book(other, seminar_date="17.04.2028")
        for client, visible, hidden in ((owner, mine, theirs), (other, theirs, mine)):
            with self.subTest(owner=visible.user_id):
                response = client.get("/account/", {"user_id": hidden.user_id, "booking_id": hidden.pk})
                self.assertContains(response, f"Заявка № {visible.pk}")
                self.assertNotContains(response, f"Заявка № {hidden.pk}")
                self.assertNotContains(response, hidden.seminar_date.strftime("%d.%m.%Y"))
                self.assertContains(response, visible.seminar_date.strftime("%d.%m.%Y"))

    def test_booking_creation_requires_csrf_even_with_authenticated_session(self):
        client = self.login()
        self.csrf(client, "/bookings/new/")
        before = self.state()
        for token in (None, "invalid-token"):
            with self.subTest(token=token):
                data = self.booking_data()
                if token is not None:
                    data["csrfmiddlewaretoken"] = token
                self.assertEqual(client.post("/bookings/new/", data).status_code, 403)
                self.assertEqual(self.state(), before)
