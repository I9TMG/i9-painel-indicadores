from django.urls import path

from . import views

app_name = "paineis"

urlpatterns = [
    path("", views.inicio, name="inicio"),
]
