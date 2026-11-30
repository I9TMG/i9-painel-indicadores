from paineis.base import Setor

from . import consultas
from .conf import PADRAO_COMPRAS

SETOR = Setor(
    codigo="compras",
    nome="Compras",
    descricao="Solicitações, pedidos e entregas, notas de compra e avaliação de fornecedores.",
    nome_setting="PAINEL_COMPRAS",
    padrao=PADRAO_COMPRAS,
    paginas=[
        ("entregas", "Solicitações e entregas"),
        ("notas", "Notas de compra"),
        ("fornecedores", "Avaliação de fornecedores"),
    ],
    paineis=consultas.PAINEIS,
)
