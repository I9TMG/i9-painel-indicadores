"""
Views do painel de RH.

Cada painel tem uma página HTML (layout e gráficos vazios) e um endpoint JSON
(/api/<painel>/) que a página consulta ao abrir e a cada ATUALIZAR_A_CADA_SEGUNDOS.
Acesso, cache e tratamento de queda do banco ficam em paineis.base.Setor.
"""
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
    if painel == "desempenho" and request.GET.get("ciclo"):
        kwargs["codigo_ciclo"] = request.GET["ciclo"][:10]
    return SETOR.resposta_api(painel, **kwargs)
