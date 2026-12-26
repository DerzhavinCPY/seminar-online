from django.core.exceptions import ValidationError

from .models import Booking
from .services import require_admin, require_user


SORTING = {
    "-created_at": ("-created_at", "-pk"),
    "created_at": ("created_at", "pk"),
    "seminar_date": ("seminar_date", "seminar_time", "pk"),
    "-seminar_date": ("-seminar_date", "-seminar_time", "-pk"),
}


def list_own(user):
    require_user(user)
    return Booking.objects.filter(user=user).select_related("room")


def list_all(admin, status="", room_id=None, seminar_date=None, sort="-created_at"):
    require_admin(admin)
    if sort not in SORTING:
        raise ValidationError("Недопустимый порядок сортировки.")
    result = Booking.objects.select_related("user", "room")
    if status:
        if status not in Booking.Status.values:
            raise ValidationError("Недопустимый статус фильтра.")
        result = result.filter(status=status)
    if room_id:
        result = result.filter(room_id=room_id)
    if seminar_date:
        result = result.filter(seminar_date=seminar_date)
    return result.order_by(*SORTING[sort])
