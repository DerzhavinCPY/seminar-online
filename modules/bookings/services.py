from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from modules.catalog.services import list_rooms

from .models import Booking


def require_user(user):
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied("Необходим вход в систему.")


def require_admin(user):
    require_user(user)
    if not user.is_staff:
        raise PermissionDenied("Доступ разрешён только администратору.")


@transaction.atomic
def create(user, room_id, seminar_date, seminar_time, payment_method):
    require_user(user)
    if not list_rooms().filter(pk=room_id).exists():
        raise ValidationError({"room": "Выберите помещение из списка."})
    booking = Booking(user=user, room_id=room_id, seminar_date=seminar_date,
                      seminar_time=seminar_time, payment_method=payment_method)
    booking.full_clean()
    booking.save()
    return booking


@transaction.atomic
def change_status(admin, booking_id, status):
    require_admin(admin)
    if status not in Booking.Status.values:
        raise ValidationError({"status": "Выберите допустимый статус."})
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if booking.status != status:
        booking.status = status
        # Отметка фиксирует первый переход и сохраняется при дальнейших изменениях.
        if booking.first_admin_status_change_at is None:
            booking.first_admin_status_change_at = timezone.now()
        booking.save(update_fields=["status", "first_admin_status_change_at"])
    return booking


def review_eligibility(user, booking_id):
    require_user(user)
    return Booking.objects.filter(pk=booking_id, user=user,
                                  first_admin_status_change_at__isnull=False).exists()
