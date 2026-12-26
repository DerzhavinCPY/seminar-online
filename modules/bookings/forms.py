from django import forms
from modules.catalog.models import RoomOption
from modules.catalog.services import list_rooms
from .models import Booking


class BookingForm(forms.Form):
    room = forms.ModelChoiceField(label="Помещение", queryset=list_rooms(), empty_label="Выберите помещение")
    seminar_date = forms.DateField(label="Дата начала семинара", input_formats=["%d.%m.%Y"],
                                  widget=forms.DateInput(format="%d.%m.%Y", attrs={"placeholder": "ДД.ММ.ГГГГ", "data-date-picker": "true", "autocomplete": "off"}))
    seminar_time = forms.TimeField(label="Предпочтительное время начала", input_formats=["%H:%M"],
                                  widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "step": "60"}))
    payment_method = forms.ChoiceField(label="Способ оплаты", choices=[("", "Выберите способ оплаты"), *Booking.PaymentMethod.choices])


class StatusForm(forms.Form):
    status = forms.ChoiceField(label="Статус", choices=Booking.Status.choices)


class FilterForm(forms.Form):
    status = forms.ChoiceField(label="Статус", required=False, choices=[("", "Все статусы"), *Booking.Status.choices])
    room = forms.ModelChoiceField(label="Помещение", required=False, queryset=RoomOption.objects.all(), empty_label="Все помещения")
    seminar_date = forms.DateField(label="Дата семинара", required=False, input_formats=["%d.%m.%Y"],
                                  widget=forms.DateInput(attrs={"placeholder": "ДД.ММ.ГГГГ", "data-date-picker": "true", "autocomplete": "off"}))
    sort = forms.ChoiceField(label="Сортировка", required=False, choices=[
        ("-created_at", "Сначала новые"), ("created_at", "Сначала ранние"),
        ("seminar_date", "По дате семинара ↑"), ("-seminar_date", "По дате семинара ↓")])
