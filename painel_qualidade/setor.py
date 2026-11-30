from paineis.base import Setor

from . import consultas
from .conf import PADRAO_QUALIDADE

SETOR = Setor(
    codigo="qualidade",
    nome="Qualidade",
    descricao="Não conformidades (RNC), causas e tratamento, riscos e melhorias.",
    nome_setting="PAINEL_QUALIDADE",
    padrao=PADRAO_QUALIDADE,
    paginas=[
        ("rnc", "RNC: situação e prazos"),
        ("causas", "RNC: onde e por quê"),
        ("riscos", "Riscos e melhorias"),
    ],
    paineis=consultas.PAINEIS,
)
