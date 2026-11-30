"""Configurações do painel de Financeiro (dicionário PAINEL_FINANCEIRO no settings.py; veja README.md)."""
from paineis.base import ler_config

PADRAO_FINANCEIRO = {"GRUPOS_PERMITIDOS": ["Financeiro"]}


def config(chave):
    return ler_config("PAINEL_FINANCEIRO", PADRAO_FINANCEIRO)[chave]
