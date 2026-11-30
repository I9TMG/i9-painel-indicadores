"""Views do painel de Projetos (mesma estrutura dos outros setores; veja paineis.base.Setor)."""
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
    if painel == "custos" and request.GET.get("projeto"):
        kwargs["projeto"] = request.GET["projeto"][:80]   # validado contra a lista de projetos em consultas.py
    return SETOR.resposta_api(painel, **kwargs)
