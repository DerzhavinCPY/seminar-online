import os
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import include, path


def index(request):
    return redirect("interface:account" if request.user.is_authenticated else "identity:login")


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    response = JsonResponse({"ready": True, "nonce": os.environ.get("SEMINAR_NONCE", "")})
    response["Cache-Control"] = "no-store"
    return response


urlpatterns = [path("", index), path("health/", health),
               path("", include("modules.identity.urls")),
               path("", include("modules.bookings.urls")),
               path("", include("modules.reviews.urls")),
               path("", include("modules.interface.urls"))]
