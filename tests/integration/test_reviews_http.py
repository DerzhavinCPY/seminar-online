from django.contrib.auth import get_user_model

from modules.bookings.models import Booking
from modules.reviews.models import Review

from .support import HttpScenarioCase


class ReviewHttpScenarios(HttpScenarioCase):
    def test_s13_s14_end_to_end_new_assigned_completed_and_repeated_reviews(self):
        owner, other, admin = self.login(), self.login("Other123"), self.administrator()
        booking = self.book(owner)
        before = self.state()
        self.assertEqual(self.review(owner, booking, "Преждевременно", follow=False).status_code, 403)
        self.assertEqual(self.state(), before)
        self.change(admin, booking, "scheduled")
        booking.refresh_from_db()
        first_time = booking.first_admin_status_change_at
        response = self.review(owner, booking, "Первый отзыв о помещении")
        self.assert_notice(response, "success")
        self.assertContains(response, "Первый отзыв о помещении")
        self.change(admin, booking, "completed")
        response = self.review(owner, booking, "Второй отзыв после завершения")
        self.assert_notice(response, "success")
        self.assertContains(response, "Первый отзыв о помещении")
        self.assertContains(response, "Второй отзыв после завершения")
        reviews = list(Review.objects.filter(booking=booking).order_by("pk"))
        self.assertEqual([r.text for r in reviews], ["Первый отзыв о помещении", "Второй отзыв после завершения"])
        self.assertTrue(all(r.author_id == self.owner.pk for r in reviews))
        booking.refresh_from_db()
        self.assertEqual(booking.status, "completed")
        self.assertEqual(booking.first_admin_status_change_at, first_time)
        foreign_page = other.get("/account/", {"booking_id": booking.pk})
        self.assertNotContains(foreign_page, "Первый отзыв о помещении")
        self.assertNotContains(foreign_page, "Второй отзыв после завершения")

    def test_s14_empty_whitespace_overlong_and_foreign_review_leave_database_unchanged(self):
        owner, other, admin = self.login(), self.login("Other123"), self.administrator()
        booking = self.book(owner)
        self.change(admin, booking, "completed")
        self.review(owner, booking, "Существующий отзыв")
        before = self.state()
        for text in ("", " \t\n ", "x" * 4001):
            with self.subTest(length=len(text)):
                response = self.review(owner, booking, text)
                self.assert_notice(response, "error")
                self.assertEqual(self.state(), before)
        for client in (other, admin):
            with self.subTest(client="other" if client is other else "admin"):
                response = self.review(client, booking, "Не владелец", follow=False)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(self.state(), before)

    def test_s14_exact_text_limit_and_client_author_cannot_override_owner(self):
        owner, admin = self.login(), self.administrator()
        booking = self.book(owner)
        self.change(admin, booking, "scheduled")
        response = self.review(owner, booking, "Я" * 4000, author=str(self.other.pk), author_id=str(self.other.pk))
        self.assert_notice(response, "success")
        saved = Review.objects.get(booking=booking)
        self.assertEqual(saved.text, "Я" * 4000)
        self.assertEqual(saved.author_id, self.owner.pk)

    def test_s14_escaped_review_text_is_safe_in_account(self):
        owner, admin = self.login(), self.administrator()
        booking = self.book(owner)
        self.change(admin, booking, "scheduled")
        text = '<script>alert("review")</script>'
        response = self.review(owner, booking, text)
        self.assert_notice(response, "success")
        self.assertEqual(Review.objects.get().text, text)
        self.assertNotContains(response, text)
        self.assertContains(response, "&lt;script&gt;")

    def test_s14_review_requires_post_and_csrf_without_changing_booking_or_reviews(self):
        owner, admin = self.login(), self.administrator()
        booking = self.book(owner)
        self.change(admin, booking, "scheduled")
        before = self.state()
        url = f"/bookings/{booking.pk}/review/"
        self.assertEqual(owner.get(url).status_code, 405)
        for token in (None, "invalid-token"):
            with self.subTest(token=token):
                data = {"text": "Без допустимого токена"}
                if token is not None:
                    data["csrfmiddlewaretoken"] = token
                self.assertEqual(owner.post(url, data).status_code, 403)
                self.assertEqual(self.state(), before)

    def test_missing_booking_review_is_refused_without_writes(self):
        owner = self.login()
        before = self.state()
        response = self.post(owner, "/bookings/999999/review/", {"text": "Несуществующая заявка"},
                             page="/account/")
        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(self.state(), before)

    def test_s17_rereading_rows_and_new_authenticated_sessions_preserves_data(self):
        owner, admin = self.login(), self.administrator()
        booking = self.book(owner, payment_method="card")
        self.change(admin, booking, "completed")
        self.review(owner, booking, "Сохранённый отзыв")
        before = self.state()
        users_before = list(get_user_model().objects.order_by("pk").values())
        self.post(owner, "/logout/", {}, page="/account/")
        owner = self.login()
        admin = self.administrator()
        self.assertContains(owner.get("/account/"), "Сохранённый отзыв")
        self.assertContains(owner.get("/account/"), "Семинар завершен")
        self.assertContains(admin.get("/control/bookings/"), f"Заявка № {booking.pk}")
        self.assertEqual(self.state(), before)
        users_after = list(get_user_model().objects.order_by("pk").values())
        for before_user, after_user in zip(users_before, users_after, strict=True):
            before_user.pop("last_login")
            after_user.pop("last_login")
            self.assertEqual(before_user, after_user)
        self.assertEqual(Booking.objects.get(pk=booking.pk).payment_method, "card")
