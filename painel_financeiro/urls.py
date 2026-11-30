from django.urls import path

from . import views

app_name = "painel_financeiro"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("api/<slug:painel>/", views.api, name="api"),
    path("<slug:painel>/", views.pagina, name="pagina"),
]
