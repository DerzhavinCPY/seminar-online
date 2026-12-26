from django.urls import path

from . import account_views

app_name = "interface"

urlpatterns = [path("account/", account_views.account, name="account")]
