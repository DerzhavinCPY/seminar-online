from django.test import TestCase

from .models import RoomOption
from .services import INITIAL_ROOMS, ensure_initial_rooms, list_rooms


class RoomTests(TestCase):
    def test_idempotent_initialization(self):
        ensure_initial_rooms()
        initial = list(list_rooms().values_list('id', 'code', 'name'))
        ensure_initial_rooms()
        self.assertEqual(initial, list(list_rooms().values_list('id', 'code', 'name')))
        self.assertEqual(set(list_rooms().values_list('code', 'name')), set(INITIAL_ROOMS))

    def test_existing_data_are_preserved_and_unknown_codes_not_listed(self):
        room = RoomOption.objects.create(code='hall', name='Существующее название')
        other = RoomOption.objects.create(code='other', name='Другая запись')
        ensure_initial_rooms()
        room.refresh_from_db()
        self.assertEqual(room.name, 'Существующее название')
        self.assertTrue(RoomOption.objects.filter(pk=other.pk).exists())
        self.assertNotIn(other, list_rooms())
