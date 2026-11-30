"""
Peças comuns a todos os painéis de setor (RH, Qualidade, ...).

Cada app de setor:
  - define suas consultas (funções que devolvem dicionários);
  - usa `Setor` para descrever nome, grupos permitidos e páginas;
  - registra o setor em apps.py (`registro.registrar(...)`), para aparecer na tela inicial.
"""
import datetime as dt
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connections
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone

logger = logging.getLogger(__name__)

PADRAO = {
    "DB_ALIAS": "default",
    "GRUPOS_PERMITIDOS": [],
    "CACHE_SEGUNDOS": 300,
    "ATUALIZAR_A_CADA_SEGUNDOS": 300,
    "MIN_GRUPO": 3,
    "TEMPLATE_BASE": "paineis/layout.html",
}


# ---------------------------------------------------------------------------
# configuração
# ---------------------------------------------------------------------------
def ler_config(nome_setting, padrao_setor=None):
    """Junta os valores padrão com o dicionário do settings (ex.: PAINEL_RH)."""
    return {**PADRAO, **(padrao_setor or {}), **getattr(settings, nome_setting, {})}


# ---------------------------------------------------------------------------
# consultas
# ---------------------------------------------------------------------------
def normalizar(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (dt.date, dt.datetime)):
        return valor.isoformat()
    if isinstance(valor, dt.timedelta):
        return valor.total_seconds()
    return valor


def consultar(alias, sql, params=None):
    """Executa um SELECT e devolve lista de dicionários."""
    with connections[alias].cursor() as cur:
        cur.execute(sql, params)
        colunas = [c[0] for c in cur.description]
        return [dict(zip(colunas, map(normalizar, linha))) for linha in cur.fetchall()]


def rotular(linhas, campo, rotulos):
    """Troca códigos do banco pelo nome (códigos sem nome confirmado ficam como estão)."""
    for linha in linhas:
        codigo = linha.get(campo)
        linha[campo] = rotulos.get(codigo, codigo if codigo not in (None, "") else "Não informado")
    return linhas


# ---------------------------------------------------------------------------
# setor: acesso, páginas e API
# ---------------------------------------------------------------------------
@dataclass
class Setor:
    codigo: str                 # "rh", "qualidade" → app painel_<codigo>, namespace das URLs "painel_<codigo>"
    nome: str                   # "RH", "Qualidade"
    descricao: str              # frase curta na tela inicial
    nome_setting: str           # "PAINEL_RH"
    paginas: list               # [("pessoas", "Pessoas e retenção"), ...]
    paineis: dict               # {"pessoas": funcao_de_consulta, ...}
    padrao: dict = field(default_factory=dict)

    # -------- configuração
    def config(self, chave):
        return ler_config(self.nome_setting, self.padrao)[chave]

    # -------- acesso
    def pode_ver(self, user):
        if not user.is_authenticated or not user.is_active:
            return False
        if user.is_superuser:
            return True
        return user.groups.filter(name__in=self.config("GRUPOS_PERMITIDOS")).exists()

    def exige_acesso(self, view):
        """Exige login e pertencer a um dos GRUPOS_PERMITIDOS do setor."""
        @login_required
        @wraps(view)
        def _view(request, *args, **kwargs):
            if not self.pode_ver(request.user):
                raise PermissionDenied(f"Sem permissão para o painel de {self.nome}.")
            return view(request, *args, **kwargs)
        return _view

    # -------- views
    def url_inicial(self):
        return reverse(f"{self.codigo_app}:pagina", args=[self.paginas[0][0]])

    def render_pagina(self, request, painel, extra=None):
        if painel not in self.paineis:
            raise Http404
        contexto = {
            "setor": self,
            "painel": painel,
            "api_url": reverse(f"{self.codigo_app}:api", args=[painel]),
            "abas": [(reverse(f"{self.codigo_app}:pagina", args=[c]), nome, c == painel) for c, nome in self.paginas],
            "painel_base": self.config("TEMPLATE_BASE"),
            "atualizar_a_cada": self.config("ATUALIZAR_A_CADA_SEGUNDOS"),
            **(extra or {}),
        }
        return render(request, f"{self.codigo_app}/{painel}.html", contexto)

    def resposta_api(self, painel, **kwargs):
        funcao = self.paineis.get(painel)
        if funcao is None:
            raise Http404
        chave = f"painel:{self.codigo}:{painel}:" + ":".join(f"{k}={v}" for k, v in sorted(kwargs.items()))
        dados = cache.get(chave)
        if dados is None:
            try:
                dados = funcao(**kwargs)
            except OperationalError:
                logger.exception("Painel %s: falha de conexão com o banco", self.nome)
                return JsonResponse(
                    {"erro": "Sem conexão com o banco de dados no momento. Tente de novo em instantes."},
                    status=503,
                )
            dados["gerado_em"] = timezone.localtime().isoformat()
            cache.set(chave, dados, self.config("CACHE_SEGUNDOS"))
        return JsonResponse(dados)

    @property
    def codigo_app(self):
        return f"painel_{self.codigo}"
