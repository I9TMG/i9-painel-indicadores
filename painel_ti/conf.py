"""Configurações do painel de TI (dicionário PAINEL_TI no settings.py; veja README.md)."""
from paineis.base import ler_config

PADRAO_TI = {"GRUPOS_PERMITIDOS": ["TI"]}


def config(chave):
    return ler_config("PAINEL_TI", PADRAO_TI)[chave]
