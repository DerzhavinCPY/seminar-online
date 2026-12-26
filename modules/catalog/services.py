from django.db import transaction

from .models import RoomOption

INITIAL_ROOMS = (
    ('hall', 'зал'),
    ('classroom', 'аудитория'),
    ('conference', 'конференц-зал'),
    ('laboratory', 'учебная лаборатория'),
)


@transaction.atomic
def ensure_initial_rooms():
    for code, name in INITIAL_ROOMS:
        RoomOption.objects.get_or_create(code=code, defaults={'name': name})
    return list_rooms()


def list_rooms():
    return RoomOption.objects.filter(code__in=[code for code, _ in INITIAL_ROOMS]).order_by('id')
