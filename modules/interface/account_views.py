from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from modules.bookings.queries import list_own
from modules.bookings.services import review_eligibility
from modules.reviews.forms import ReviewForm
from modules.reviews.queries import list_for_own_bookings


@never_cache
@login_required
@require_GET
def account(request):
    reviews_by_booking = {}
    for review in list_for_own_bookings(request.user):
        reviews_by_booking.setdefault(review.booking_id, []).append(review)

    # Данные и права предоставляют предметные модули; кабинет только собирает их.
    booking_cards = []
    for booking in list_own(request.user):
        can_review = review_eligibility(request.user, booking.pk)
        booking_cards.append({
            "booking": booking,
            "reviews": reviews_by_booking.get(booking.pk, []),
            "can_review": can_review,
            "review_form": ReviewForm(auto_id=f"review-{booking.pk}-%s") if can_review else None,
        })

    return render(request, "interface/account.html", {"booking_cards": booking_cards})
