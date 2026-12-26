from urllib.parse import parse_qs, urlsplit

from modules.bookings.models import Booking

from .support import HttpScenarioCase, PageElements


class AdministrationHttpScenarios(HttpScenarioCase):
    def test_s10_administrator_sees_bookings_from_both_users(self):
        owner, other = self.login(), self.login("Other123")
        rows = [self.book(owner), self.book(other)]
        admin = self.administrator()
        self.assertFalse(self.admin.is_superuser)
        response = admin.get("/control/bookings/")
        self.assertEqual(response.status_code, 200)
        for booking in rows:
            self.assertContains(response, f"Заявка № {booking.pk}")
        self.assertContains(response, self.owner.username)
        self.assertContains(response, self.other.username)

    def test_s10_ordinary_user_cannot_access_panel_or_change_own_or_foreign_status(self):
        owner, other = self.login(), self.login("Other123")
        rows = [self.book(owner), self.book(other)]
        before = self.state()
        self.assertEqual(owner.get("/control/bookings/").status_code, 403)
        for booking in rows:
            with self.subTest(booking=booking.pk):
                response = self.post(owner, f"/control/bookings/{booking.pk}/status/",
                                     {"status": "completed", "is_staff": "1"}, page="/account/")
                self.assertEqual(response.status_code, 403)
                self.assertEqual(self.state(), before)

    def test_s11_s13_both_first_transitions_and_later_changes_reach_owner_account(self):
        owner, admin = self.login(), self.administrator()
        labels = {"new": "Новая", "scheduled": "Семинар назначен", "completed": "Семинар завершен"}
        for first_status, later_status in (("scheduled", "completed"), ("completed", "scheduled")):
            with self.subTest(first_status=first_status):
                booking = self.book(owner)
                self.assertIsNone(booking.first_admin_status_change_at)
                response = self.change(admin, booking, first_status)
                self.assert_notice(response, "success")
                booking.refresh_from_db()
                first_time = booking.first_admin_status_change_at
                self.assertEqual(booking.status, first_status)
                self.assertIsNotNone(first_time)
                self.assertContains(owner.get("/account/"), labels[first_status])
                self.assertContains(owner.get("/account/"), f'action="/bookings/{booking.pk}/review/"')
                for following in (later_status, "new"):
                    self.change(admin, booking, following)
                    booking.refresh_from_db()
                    self.assertEqual(booking.status, following)
                    self.assertEqual(booking.first_admin_status_change_at, first_time)
                    response = owner.get("/account/")
                    self.assertContains(response, labels[following])
                    self.assertContains(response, f'action="/bookings/{booking.pk}/review/"')

    def test_s12_saving_new_without_change_does_not_unlock_review(self):
        owner, admin = self.login(), self.administrator()
        booking = self.book(owner)
        before = self.state()
        self.change(admin, booking, "new")
        self.assertEqual(self.state(), before)
        response = owner.get("/account/")
        self.assertNotContains(response, f'action="/bookings/{booking.pk}/review/"')
        response = self.review(owner, booking, "Ещё нельзя", follow=False)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.state(), before)

    def test_s11_invalid_status_csrf_and_get_leave_status_and_first_change_intact(self):
        owner, admin = self.login(), self.administrator()
        booking = self.book(owner)
        for initial in ("new", "scheduled"):
            with self.subTest(initial=initial):
                if initial != "new":
                    self.change(admin, booking, initial)
                before = self.state()
                response = self.change(admin, booking, "invalid-status")
                self.assert_notice(response, "error")
                self.assertEqual(self.state(), before)
                url = f"/control/bookings/{booking.pk}/status/"
                self.assertEqual(admin.get(url).status_code, 405)
                for token in (None, "invalid-token"):
                    data = {"status": "completed"}
                    if token is not None:
                        data["csrfmiddlewaretoken"] = token
                    self.assertEqual(admin.post(url, data).status_code, 403)
                    self.assertEqual(self.state(), before)

    def test_s10_revoked_or_inactive_admin_session_loses_access(self):
        owner = self.login()
        booking = self.book(owner)
        admin = self.administrator()
        token = self.csrf(admin, "/control/bookings/")
        before = self.state()
        self.admin.is_staff = False
        self.admin.save(update_fields=["is_staff"])
        self.assertEqual(admin.get("/control/bookings/").status_code, 403)
        self.assertEqual(admin.post(f"/control/bookings/{booking.pk}/status/",
                                   {"status": "completed", "csrfmiddlewaretoken": token}).status_code, 403)
        self.admin.is_staff, self.admin.is_active = True, False
        self.admin.save(update_fields=["is_staff", "is_active"])
        response = admin.get("/control/bookings/")
        self.assertRedirects(response, "/login/?next=/control/bookings/")
        self.assertEqual(self.state(), before)

    def test_missing_booking_status_returns_404_without_writes(self):
        admin = self.administrator()
        before = self.state()
        response = self.post(admin, "/control/bookings/999999/status/", {"status": "scheduled"},
                             page="/control/bookings/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.state(), before)


class AdministrativeListHttpScenarios(HttpScenarioCase):
    def setUp(self):
        self.owner_client = self.login()
        self.admin_client = self.administrator()
        self.rows = []
        for index in range(12):
            self.rows.append(self.book(self.owner_client, seminar_date="03.02.2027",
                                       seminar_time=f"{11 - index:02}:00"))
        self.different = self.book(self.owner_client, room=str(self.rooms[1].pk),
                                   seminar_date="17.04.2028", seminar_time="15:45", payment_method="card")
        self.change(self.admin_client, self.different, "completed")

    def row_ids(self, response):
        self.assertEqual(response.status_code, 200)
        rows = list(response.context["bookings"])
        for row in rows:
            self.assertContains(response, f"Заявка № {row.pk}")
        return [row.pk for row in rows]

    def test_s15_each_filter_and_combination_select_the_expected_rows(self):
        for params in ({"status": "completed"}, {"room": str(self.rooms[1].pk)},
                       {"seminar_date": "17.04.2028"},
                       {"status": "completed", "room": str(self.rooms[1].pk), "seminar_date": "17.04.2028"}):
            with self.subTest(params=params):
                response = self.admin_client.get("/control/bookings/", params)
                self.assertEqual(self.row_ids(response), [self.different.pk])
                self.assertEqual(response.context["page_obj"].paginator.count, 1)

    def test_s15_all_sort_options_and_pagination_preserve_filter_and_sort(self):
        fixtures = self.rows + [Booking.objects.get(pk=self.different.pk)]
        expectations = {
            "created_at": sorted(fixtures, key=lambda row: (row.created_at, row.pk)),
            "-created_at": sorted(fixtures, key=lambda row: (row.created_at, row.pk), reverse=True),
            "seminar_date": sorted(fixtures, key=lambda row: (row.seminar_date, row.seminar_time, row.pk)),
            "-seminar_date": sorted(fixtures, key=lambda row: (row.seminar_date, row.seminar_time, row.pk), reverse=True),
        }
        for sort, expected in expectations.items():
            with self.subTest(sort=sort):
                ids = []
                for page in (1, 2):
                    response = self.admin_client.get("/control/bookings/", {"sort": sort, "page": page})
                    ids.extend(self.row_ids(response))
                self.assertEqual(ids, [row.pk for row in expected])
        params = {"status": "new", "room": str(self.rooms[0].pk),
                  "seminar_date": "03.02.2027", "sort": "seminar_date"}
        response = self.admin_client.get("/control/bookings/", params)
        first_ids = self.row_ids(response)
        links = [a["href"] for a in PageElements(response).attrs("a")
                 if parse_qs(urlsplit(a.get("href", "")).query).get("page") == ["2"]]
        self.assertEqual(len(links), 1)
        self.assertEqual(parse_qs(urlsplit(links[0]).query), {**{k: [v] for k, v in params.items()}, "page": ["2"]})
        response = self.admin_client.get("/control/bookings/" + links[0])
        second_ids = self.row_ids(response)
        self.assertFalse(set(first_ids) & set(second_ids))
        expected = sorted(self.rows, key=lambda row: (row.seminar_time, row.pk))
        self.assertEqual(first_ids + second_ids, [row.pk for row in expected])
        self.assertEqual(len(first_ids), 10)
        self.assertEqual(len(second_ids), 2)
        back_links = [a["href"] for a in PageElements(response).attrs("a")
                      if parse_qs(urlsplit(a.get("href", "")).query).get("page") == ["1"]]
        self.assertTrue(back_links)
        self.assertEqual(self.row_ids(self.admin_client.get("/control/bookings/" + back_links[0])), first_ids)

    def test_s15_invalid_parameters_show_error_without_success_and_empty_result_is_clear(self):
        before = self.state()
        for params in ({"sort": "user__password"}, {"status": "invalid"},
                       {"room": "999999"}, {"seminar_date": "31.02.2027"}):
            with self.subTest(params=params):
                response = self.admin_client.get("/control/bookings/", params)
                self.assert_notice(response, "error")
                self.assertEqual(self.row_ids(response), [])
                self.assertEqual(self.state(), before)
        response = self.admin_client.get("/control/bookings/", {"status": "scheduled"})
        self.assertEqual(self.row_ids(response), [])
        self.assertContains(response, "Заявки не найдены")

    def test_s15_invalid_page_does_not_crash_or_change_rows(self):
        before = self.state()
        for page in ("invalid", "-1", "999999"):
            with self.subTest(page=page):
                response = self.admin_client.get("/control/bookings/", {"page": page})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["page_obj"].paginator.count, 13)
                self.assertEqual(self.state(), before)
