from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from painel_rh.conf import config

TABELAS = [
    "rh_funcionario", "rh_vinculoempregaticio", "rh_lotacaoorganizacional", "core_setororganizacional",
    "rh_avaliacaodesempenho", "rh_resultadopontorhid", "rh_vaga", "rh_candidatura", "rh_pesquisademissional",
    "usuarios_customuser", "qualidade_rnc", "qualidade_rnc_responsaveis", "qualidade_local", "qualidade_equipamento",
    "qualidade_rnceficaciaimagem", "qualidade_rnceficaciapdf", "qualidade_riscomelhoria",
    "qualidade_riscomelhoria_responsaveis",
    "financeiro_contapagar", "financeiro_baixacontapagar", "financeiro_fornecedor",
    "compras_operacaocompras", "compras_documentocompraomie", "compras_itemcompraomie", "compras_produtoomie",
    "compras_avaliacaofornecedor", "compras_respostaavaliacao", "compras_perguntaavaliacao", "compras_comprassynclog",
    "compras_pmsprojeto", "compras_pmstarefa", "compras_pmscustotarefa", "compras_pmscustotemporalmensal", "compras_pmsedt",
    "engenharia_estruturaproduto", "core_perfilorganizacional",
    "ti_chamado", "ti_solicitacaodesenvolvimento", "ti_projetodesenvolvimento", "ti_requisito", "ti_sprintti",
    "ti_sprintrequisito", "ti_homologacaoprojeto", "ti_pendenciausuarioprojeto", "ti_solicitacaoalteracaoescopo",
    "ti_auditoriausuario", "ti_auditoriapapel",
]
# Tabelas do esquema "Omie" (conferidas à parte)
TABELAS_OMIE = ["contas_pagar", "contas_receber", "clientes", "projetos", "departamentos"]


class Command(BaseCommand):
    help = "Testa a conexão usada pelo painel (somente leitura) e confere se as tabelas existem. Não mostra dados."

    def handle(self, *args, **opcoes):
        alias = config("DB_ALIAS")
        cfg = connections[alias].settings_dict
        self.stdout.write(f'Conexão "{alias}": {cfg["USER"]}@{cfg["HOST"]}:{cfg["PORT"]}/{cfg["NAME"]}')
        try:
            with connections[alias].cursor() as cur:
                cur.execute("SELECT current_setting('server_version'), current_setting('transaction_read_only')")
                versao, somente_leitura = cur.fetchone()
                cur.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_name = ANY(%s)",
                    [TABELAS],
                )
                existentes = {r[0] for r in cur.fetchall()}
                cur.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'Omie' AND table_name = ANY(%s)",
                    [TABELAS_OMIE],
                )
                existentes |= {"Omie." + r[0] for r in cur.fetchall()}
        except Exception as erro:
            raise CommandError(f"Não conectou: {erro}")

        self.stdout.write(f"PostgreSQL {versao}")
        if somente_leitura == "on":
            self.stdout.write(self.style.SUCCESS("Somente leitura: SIM (o banco recusa qualquer gravação vinda do painel)"))
        else:
            self.stdout.write(self.style.WARNING("Somente leitura: NÃO (normal no modo teste; no modo real deveria ser SIM)"))
        faltando = [t for t in TABELAS + ["Omie." + t for t in TABELAS_OMIE] if t not in existentes]
        if faltando:
            raise CommandError("Tabelas não encontradas: " + ", ".join(faltando))
        self.stdout.write(self.style.SUCCESS(f"Todas as {len(TABELAS) + len(TABELAS_OMIE)} tabelas usadas pelos painéis foram encontradas."))
