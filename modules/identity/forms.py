from django import forms

from .models import User


class RegistrationForm(forms.ModelForm):
    password = forms.CharField(label='Пароль', min_length=8, strip=False, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    class Meta:
        model = User
        fields = ['username', 'password', 'full_name', 'phone', 'email']
