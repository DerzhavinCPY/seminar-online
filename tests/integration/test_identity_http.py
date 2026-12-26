from django.contrib.auth import get_user_model

from .support import HttpScenarioCase, PageElements


class IdentityHttpScenarios(HttpScenarioCase):
    def registration(self, **changes):
        return {"username": "Abc123", "password": "Pass1234", "full_name": "Алекс",
                "phone": "+44 (20) 123-45", "email": "person@example.test", **changes}

    def register(self, client, data, *, follow=False):
        return self.post(client, "/register/", data, page="/register/", follow=follow)

    def test_s01_registration_login_navigation_and_post_logout(self):
        client = self.browser()
        self.assertRedirects(client.get("/"), "/login/")
        login_page = client.get("/login/")
        self.assertContains(login_page, "Еще не зарегистрированы?")
        self.assertIn("/register/", [a.get("href") for a in PageElements(login_page).attrs("a")])
        registration_page = client.get("/register/")
        self.assertIn("/login/", [a.get("href") for a in PageElements(registration_page).attrs("a")])
        count = get_user_model().objects.count()
        data = self.registration(is_staff="1", is_superuser="1")
        response = self.register(client, data, follow=True)
        self.assert_notice(response, "success")
        self.assertEqual(get_user_model().objects.count(), count + 1)
        user = get_user_model().objects.get(username="Abc123")
        self.assertEqual((user.full_name, user.phone, user.email),
                         (data["full_name"], data["phone"], data["email"]))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertNotEqual(user.password, data["password"])
        self.assertTrue(user.check_password(data["password"]))
        response = self.post(client, "/login/", {"username": "Abc123", "password": data["password"]},
                             page="/login/", follow=True)
        self.assertContains(response, "Личный кабинет")
        self.assertEqual(client.session["_auth_user_id"], str(user.pk))
        self.assertRedirects(client.get("/"), "/account/")
        self.assertEqual(client.get("/logout/").status_code, 405)
        self.assertEqual(client.session["_auth_user_id"], str(user.pk))
        response = self.post(client, "/logout/", {}, page="/account/")
        self.assertRedirects(response, "/login/")
        self.assertNotIn("_auth_user_id", client.session)
        self.assertRedirects(client.get("/account/"), "/login/?next=/account/")

    def test_s01_s03_missing_fields_and_invalid_values_leave_no_user(self):
        cases = [(field, "") for field in self.registration()]
        cases += [("username", value) for value in (
            "Owner123", "Ab123", "Ab_123", "Абв123", "abcdef", "123456",
        )]
        cases += [("password", "Pass123"), ("full_name", "Я" * 201),
                  ("phone", "1" * 33), ("phone", "+() -"), ("phone", "123abc"),
                  ("phone", "12+34"), ("email", "incorrect-address")]
        client = self.browser()
        original_ids = list(get_user_model().objects.order_by("pk").values_list("pk", flat=True))
        for field, value in cases:
            with self.subTest(field=field, value=value):
                response = self.register(client, self.registration(**{field: value}))
                self.assert_form_error(response, field)
                self.assertEqual(list(get_user_model().objects.order_by("pk").values_list("pk", flat=True)), original_ids)
                self.assertNotContains(response, 'value="Pass1234"')

    def test_s03_exact_boundaries_and_same_email_are_accepted(self):
        client = self.browser()
        data = self.registration(full_name="Я" * 200, phone="1" * 32,
                                 email=self.owner.email)
        response = self.register(client, data)
        self.assertRedirects(response, "/login/", fetch_redirect_response=False)
        saved = get_user_model().objects.get(username="Abc123")
        self.assertEqual(saved.full_name, data["full_name"])
        self.assertEqual(saved.phone, data["phone"])
        self.assertEqual(saved.email, self.owner.email)

    def test_s04_wrong_credentials_do_not_start_session_or_expose_profile(self):
        client = self.browser()
        for username, password in ((self.owner.username, "Wrong123"), ("Absent123", self.password)):
            with self.subTest(username=username):
                response = self.post(client, "/login/", {"username": username, "password": password}, page="/login/")
                self.assert_form_error(response, "__all__")
                self.assertNotIn("_auth_user_id", client.session)
                self.assertNotContains(response, self.owner.email)
                self.assertNotContains(response, self.owner.full_name)
                self.assertNotContains(response, f'value="{password}"')

    def test_s04_inactive_account_cannot_log_in(self):
        self.owner.is_active = False
        self.owner.save(update_fields=["is_active"])
        client = self.browser()
        response = self.post(client, "/login/", {"username": self.owner.username, "password": self.password}, page="/login/")
        self.assert_form_error(response, "__all__")
        self.assertNotIn("_auth_user_id", client.session)

    def test_csrf_registration_login_and_logout_have_no_side_effects(self):
        client = self.browser()
        self.csrf(client, "/register/")
        count = get_user_model().objects.count()
        for url, data in (("/register/", self.registration()),
                          ("/login/", {"username": self.owner.username, "password": self.password})):
            for token in (None, "invalid-token"):
                with self.subTest(url=url, token=token):
                    payload = dict(data)
                    if token is not None:
                        payload["csrfmiddlewaretoken"] = token
                    self.assertEqual(client.post(url, payload).status_code, 403)
                    self.assertEqual(get_user_model().objects.count(), count)
                    self.assertNotIn("_auth_user_id", client.session)
        client = self.login()
        self.assertEqual(client.post("/logout/", {}).status_code, 403)
        self.assertEqual(client.session["_auth_user_id"], str(self.owner.pk))
