"""Views do painel de Qualidade (mesma estrutura do painel de RH; veja paineis.base.Setor)."""
from django.shortcuts import redirect

from .setor import SETOR


@SETOR.exige_acesso
def inicio(request):
    return redirect(SETOR.url_inicial())


@SETOR.exige_acesso
def pagina(request, painel):
    return SETOR.render_pagina(request, painel)


@SETOR.exige_acesso
def api(request, painel):
    kwargs = {}
    if painel == "causas" and request.GET.get("periodo"):
        kwargs["periodo"] = request.GET["periodo"][:10]
    return SETOR.resposta_api(painel, **kwargs)
