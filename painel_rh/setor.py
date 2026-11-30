from paineis.base import Setor

from . import consultas
from .conf import PADRAO_RH

SETOR = Setor(
    codigo="rh",
    nome="RH",
    descricao="Pessoas e retenção, desempenho, ponto e recrutamento.",
    nome_setting="PAINEL_RH",
    padrao=PADRAO_RH,
    paginas=[
        ("pessoas", "Pessoas e retenção"),
        ("desempenho", "Desempenho"),
        ("ponto", "Ponto"),
        ("recrutamento", "Recrutamento"),
    ],
    paineis=consultas.PAINEIS,
)
