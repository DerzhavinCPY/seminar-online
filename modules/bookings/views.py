from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_http_methods

from . import queries, services
from .forms import BookingForm, FilterForm, StatusForm
from .models import Booking


@login_required
@require_http_methods(["GET", "POST"])
def new(request):
    services.require_user(request.user)
    form = BookingForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            services.create(request.user, data["room"].pk, data["seminar_date"], data["seminar_time"], data["payment_method"])
        except ValidationError:
            form.add_error(None, "Проверьте данные заявки.")
        except DatabaseError:
            form.add_error(None, "Не удалось сохранить заявку. Повторите попытку.")
        else:
            messages.success(request, "Заявка отправлена на согласование.")
            return redirect("interface:account")
    return render(request, "bookings/new.html", {"form": form})


@login_required
def control(request):
    services.require_admin(request.user)
    form = FilterForm(request.GET)
    if form.is_valid():
        data = form.cleaned_data
        rows = queries.list_all(request.user, status=data["status"],
                                room_id=data["room"].pk if data["room"] else None,
                                seminar_date=data["seminar_date"], sort=data["sort"] or "-created_at")
    else:
        messages.error(request, "Проверьте параметры фильтрации.")
        rows = Booking.objects.none()
    page = Paginator(rows, 10).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "bookings/control.html", {"form": form, "page_obj": page,
                  "bookings": page.object_list, "statuses": Booking.Status.choices,
                  "query_string": params.urlencode()})


@login_required
@require_POST
def status(request, booking_id):
    services.require_admin(request.user)
    form = StatusForm(request.POST)
    if form.is_valid():
        try:
            booking = services.change_status(request.user, booking_id, form.cleaned_data["status"])
        except Booking.DoesNotExist as exc:
            raise Http404("Заявка не найдена.") from exc
        except (ValidationError, DatabaseError):
            messages.error(request, "Не удалось изменить статус. Повторите попытку.")
        else:
            messages.success(request, f"Статус заявки № {booking.pk}: {booking.get_status_display()}.")
    else:
        messages.error(request, "Выберите допустимый статус.")
    return redirect("bookings:control")
