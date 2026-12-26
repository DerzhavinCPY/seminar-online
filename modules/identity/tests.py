from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import User
from .services import ensure_initial_admin, register


class RegistrationTests(TestCase):
    def data(self, **changes):
        values = dict(username='Abc123', password='12345678', full_name='Имя', phone='+1 (23)-45', email='a@example.com')
        values.update(changes)
        return values

    def test_registration_hashes_password_and_trims_fields(self):
        user = register(**self.data(full_name=' Имя '))
        self.assertTrue(user.check_password('12345678'))
        self.assertEqual(user.full_name, 'Имя')
        self.assertFalse(user.is_staff)

    def test_invalid_values_do_not_create_user(self):
        for field, values in {
            'username': ['Ab123', 'abcdef', '123456', 'Абв123', 'Abc_123'],
            'password': ['1234567', ''],
            'full_name': ['', 'x' * 201],
            'phone': ['', '---', '123+4', 'x123', '1' * 33],
            'email': ['', 'invalid'],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValidationError):
                        register(**self.data(**{field: value}))
                    self.assertEqual(User.objects.count(), 0)

    def test_boundaries_and_duplicate(self):
        register(**self.data(full_name='x' * 200, phone='1' * 32))
        with self.assertRaises(ValidationError):
            register(**self.data())
        self.assertEqual(User.objects.count(), 1)

    def test_password_spaces_are_preserved(self):
        user = register(**self.data(password=' 123456 '))
        self.assertTrue(user.check_password(' 123456 '))


class InitialAdminTests(TestCase):
    def test_creation_and_preservation(self):
        user = ensure_initial_admin()
        self.assertTrue(user.is_staff and user.is_active)
        self.assertTrue(user.check_password('Admin2026'))
        user.set_password('changed-password')
        user.save()
        self.assertEqual(ensure_initial_admin().password, user.password)
        self.assertEqual(User.objects.count(), 1)

    def test_conflicts_do_not_escalate_or_reset(self):
        for active, staff in [(True, False), (False, True), (False, False)]:
            with self.subTest(active=active, staff=staff):
                user = User.objects.create_user(username='Admin2026', password='original', is_active=active, is_staff=staff)
                with self.assertRaises(ValidationError):
                    ensure_initial_admin()
                user.refresh_from_db()
                self.assertEqual((user.is_active, user.is_staff), (active, staff))
                self.assertTrue(user.check_password('original'))
                user.delete()


class AuthenticationTests(TestCase):
    def test_login_logout_and_invalid_credentials(self):
        register(username='Abc123', password='12345678', full_name='Имя', phone='123', email='a@example.com')
        response = self.client.post(reverse('identity:login'), {'username': 'Abc123', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        response = self.client.post(reverse('identity:login'), {'username': 'Abc123', 'password': '12345678'})
        self.assertRedirects(response, '/account/', fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse('identity:logout')).status_code, 405)
        self.client.post(reverse('identity:logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_destination(self):
        ensure_initial_admin()
        response = self.client.post(reverse('identity:login'), {'username': 'Admin2026', 'password': 'Admin2026'})
        self.assertRedirects(response, '/control/bookings/', fetch_redirect_response=False)
