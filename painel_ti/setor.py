from paineis.base import Setor

from . import consultas
from .conf import PADRAO_TI

SETOR = Setor(
    codigo="ti",
    nome="TI",
    descricao="Chamados, desenvolvimento de sistemas e sprints.",
    nome_setting="PAINEL_TI",
    padrao=PADRAO_TI,
    paginas=[
        ("chamados", "Chamados"),
        ("desenvolvimento", "Desenvolvimento"),
        ("sprints", "Sprints"),
    ],
    paineis=consultas.PAINEIS,
)
