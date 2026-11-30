from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("painel/", include("paineis.urls")),
    path("painel/rh/", include("painel_rh.urls")),
    path("painel/qualidade/", include("painel_qualidade.urls")),
    path("painel/financeiro/", include("painel_financeiro.urls")),
    path("painel/compras/", include("painel_compras.urls")),
    path("painel/projetos/", include("painel_projetos.urls")),
    path("painel/ti/", include("painel_ti.urls")),
    path("", RedirectView.as_view(url="/painel/", permanent=False)),
]
