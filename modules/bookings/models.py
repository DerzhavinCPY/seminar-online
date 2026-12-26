from django.conf import settings
from django.db import models


class Booking(models.Model):
    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Наличные"
        CARD = "card", "Банковская карта"

    class Status(models.TextChoices):
        NEW = "new", "Новая"
        SCHEDULED = "scheduled", "Семинар назначен"
        COMPLETED = "completed", "Семинар завершен"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings")
    room = models.ForeignKey("catalog.RoomOption", on_delete=models.PROTECT, related_name="bookings")
    seminar_date = models.DateField("Дата начала семинара")
    seminar_time = models.TimeField("Предпочтительное время начала")
    payment_method = models.CharField("Способ оплаты", max_length=4, choices=PaymentMethod.choices)
    status = models.CharField("Статус", max_length=9, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)
    first_admin_status_change_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="booking_user_created"),
            models.Index(fields=["status", "seminar_date"], name="booking_status_date"),
            models.Index(fields=["room", "seminar_date"], name="booking_room_date"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=["new", "scheduled", "completed"]), name="booking_valid_status"),
            models.CheckConstraint(condition=models.Q(payment_method__in=["cash", "card"]), name="booking_valid_payment"),
        ]

    def __str__(self):
        return f"Заявка № {self.pk}"
