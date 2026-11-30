"""Configurações do painel de Compras (dicionário PAINEL_COMPRAS no settings.py; veja README.md)."""
from paineis.base import ler_config

PADRAO_COMPRAS = {"GRUPOS_PERMITIDOS": ["Compras"]}


def config(chave):
    return ler_config("PAINEL_COMPRAS", PADRAO_COMPRAS)[chave]
