from django.db import models


class RoomOption(models.Model):
    code = models.CharField('Код', max_length=32, unique=True)
    name = models.CharField('Наименование', max_length=100)

    def __str__(self):
        return self.name
