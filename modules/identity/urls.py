from django.urls import path

from . import views

app_name = 'identity'
urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.SignInView.as_view(), name='login'),
    path('logout/', views.sign_out, name='logout'),
]
