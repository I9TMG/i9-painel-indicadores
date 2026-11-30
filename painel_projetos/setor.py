from paineis.base import Setor

from . import consultas
from .conf import PADRAO_PROJETOS

SETOR = Setor(
    codigo="projetos",
    nome="Projetos",
    descricao="Custos previstos × realizados, curva de custos e andamento da produção.",
    nome_setting="PAINEL_PROJETOS",
    padrao=PADRAO_PROJETOS,
    paginas=[
        ("custos", "Custos dos projetos"),
        ("producao", "Produção"),
    ],
    paineis=consultas.PAINEIS,
)
