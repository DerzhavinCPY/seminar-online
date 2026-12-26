from modules.bookings.services import require_user
from .models import Review


def list_for_own_bookings(user):
    require_user(user)
    return Review.objects.filter(booking__user=user, author=user).select_related("booking")
