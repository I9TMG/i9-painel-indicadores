"""Configurações do painel de RH (dicionário PAINEL_RH no settings.py; veja README.md)."""
from paineis.base import ler_config

PADRAO_RH = {"GRUPOS_PERMITIDOS": ["RH"]}


def config(chave):
    return ler_config("PAINEL_RH", PADRAO_RH)[chave]
