from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import RegistrationForm
from .services import register as register_user


def register(request):
    if request.user.is_authenticated:
        return redirect('/account/')
    form = RegistrationForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        try:
            register_user(**form.cleaned_data)
        except ValidationError as error:
            if hasattr(error, 'message_dict'):
                for field, errors in error.message_dict.items():
                    form.add_error(field if field in form.fields else None, errors)
            else:
                form.add_error(None, error)
        else:
            messages.success(request, 'Регистрация завершена. Войдите в систему.')
            return redirect('identity:login')
    return render(request, 'identity/register.html', {'form': form})


class SignInView(LoginView):
    template_name = 'identity/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        return '/control/bookings/' if self.request.user.is_staff else '/account/'


@require_POST
@login_required
def sign_out(request):
    logout(request)
    return redirect('identity:login')
