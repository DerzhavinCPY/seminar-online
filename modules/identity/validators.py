import re

from django.core.exceptions import ValidationError


def validate_username(value):
    if not re.fullmatch(r'(?=.*[A-Za-z])(?=.*[0-9])[A-Za-z0-9]{6,150}', value):
        raise ValidationError('Логин: от 6 до 150 символов, только латинские буквы и цифры; нужны оба типа символов.')


def validate_phone(value):
    if not re.fullmatch(r'\+?[0-9 ()-]+', value) or not re.search(r'[0-9]', value):
        raise ValidationError('Укажите телефон: цифры, пробелы, скобки, дефис и необязательный плюс в начале.')
