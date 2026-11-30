"""Configurações do painel de Projetos (dicionário PAINEL_PROJETOS no settings.py; veja README.md)."""
from paineis.base import ler_config

PADRAO_PROJETOS = {"GRUPOS_PERMITIDOS": ["Projetos"]}


def config(chave):
    return ler_config("PAINEL_PROJETOS", PADRAO_PROJETOS)[chave]
