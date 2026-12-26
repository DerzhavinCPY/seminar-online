from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import User


def register(*, username, password, full_name, phone, email):
    user = User(username=username.strip(), full_name=full_name.strip(), phone=phone.strip(), email=email.strip())
    if len(password) < 8:
        raise ValidationError({'password': 'Пароль должен содержать не менее 8 символов.'})
    user.set_password(password)
    user.full_clean()
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        if User.objects.filter(username=user.username).exists():
            raise ValidationError({'username': 'Этот логин уже занят.'}) from None
        raise
    return user


@transaction.atomic
def ensure_initial_admin():
    # Начальный доступ задан требованиями; существующая запись не изменяется.
    user = User.objects.filter(username='Admin2026').first()
    if user is None:
        user = User.objects.create_user(username='Admin2026', password='Admin2026', is_active=True, is_staff=True)
    elif not user.is_active or not user.is_staff:
        raise ValidationError('Конфликт начальной учётной записи Admin2026: требуется активный администратор.')
    return user
