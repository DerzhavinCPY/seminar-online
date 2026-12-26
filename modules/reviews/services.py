from django.core.exceptions import PermissionDenied
from django.db import transaction
from modules.bookings.services import review_eligibility

from .models import Review


@transaction.atomic
def create(user, booking_id, text):
    if not review_eligibility(user, booking_id):
        raise PermissionDenied("Отзыв доступен владельцу после изменения статуса администратором.")
    review = Review(booking_id=booking_id, author=user, text=text.strip() if isinstance(text, str) else text)
    review.full_clean()
    review.save()
    return review
