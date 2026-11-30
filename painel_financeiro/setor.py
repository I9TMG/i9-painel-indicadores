from paineis.base import Setor

from . import consultas
from .conf import PADRAO_FINANCEIRO

SETOR = Setor(
    codigo="financeiro",
    nome="Financeiro",
    descricao="Contas a pagar, contas a receber e fluxo de caixa previsto.",
    nome_setting="PAINEL_FINANCEIRO",
    padrao=PADRAO_FINANCEIRO,
    paginas=[
        ("pagar", "Contas a pagar"),
        ("receber", "Contas a receber"),
        ("fluxo", "Fluxo de caixa"),
    ],
    paineis=consultas.PAINEIS,
)
