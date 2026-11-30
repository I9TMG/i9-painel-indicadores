"""Configurações do painel de Qualidade (dicionário PAINEL_QUALIDADE no settings.py; veja README.md)."""
from paineis.base import ler_config

PADRAO_QUALIDADE = {"GRUPOS_PERMITIDOS": ["Qualidade"]}


def config(chave):
    return ler_config("PAINEL_QUALIDADE", PADRAO_QUALIDADE)[chave]
