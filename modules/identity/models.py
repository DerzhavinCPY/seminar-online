from django.contrib.auth.models import AbstractUser
from django.db import models

from .validators import validate_phone, validate_username


class User(AbstractUser):
    username = models.CharField('Логин', max_length=150, unique=True, validators=[validate_username])
    full_name = models.CharField('ФИО', max_length=200)
    phone = models.CharField('Телефон', max_length=32, validators=[validate_phone])
    email = models.EmailField('Электронная почта')
