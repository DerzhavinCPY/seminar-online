from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from . import services
from .forms import ReviewForm


@login_required
@require_POST
def create(request, booking_id):
    form = ReviewForm(request.POST)
    if form.is_valid():
        try:
            services.create(request.user, booking_id, form.cleaned_data["text"])
        except ValidationError:
            messages.error(request, "Проверьте текст отзыва.")
        except DatabaseError:
            messages.error(request, "Не удалось сохранить отзыв. Повторите попытку.")
        else:
            messages.success(request, "Отзыв сохранён.")
    else:
        messages.error(request, "Введите непустой отзыв длиной не более 4000 символов.")
    return redirect("interface:account")
