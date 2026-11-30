"""Views do painel de Financeiro (mesma estrutura dos outros setores; veja paineis.base.Setor)."""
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
    return SETOR.resposta_api(painel)
