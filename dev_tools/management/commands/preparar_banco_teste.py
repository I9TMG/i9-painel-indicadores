from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from dev_tools import banco_teste


class Command(BaseCommand):
    help = "Cria as tabelas de todos os setores (a partir dos DDLs) e carrega dados FICTÍCIOS num banco LOCAL de teste."

    def add_arguments(self, parser):
        parser.add_argument("--recriar", action="store_true", help="apaga as tabelas rh_* e qualidade_* antes de recriar")

    def handle(self, *args, **opcoes):
        nome = str(connection.settings_dict["NAME"])
        if not settings.DEBUG or connection.vendor != "postgresql" or "teste" not in nome.lower():
            raise CommandError(
                f'Recusado: o banco "{nome}" não parece ser de teste. '
                'Este comando só roda com DEBUG ligado e em bancos com "teste" no nome.'
            )

        existentes = banco_teste.tabelas_existentes()
        if existentes and not opcoes["recriar"]:
            raise CommandError(f"O banco já tem {len(existentes)} tabelas dos painéis. Use --recriar para apagar e montar de novo.")

        with transaction.atomic():
            if existentes:
                banco_teste.apagar_estrutura()
            banco_teste.criar_estrutura()
            resultado = banco_teste.gerar_dados()
            qualidade = banco_teste.gerar_dados_qualidade()
            banco_teste.gerar_dados_setores()

        self.stdout.write(self.style.SUCCESS(
            f'Banco "{nome}" pronto: {resultado["funcionarios"]} funcionários fictícios ({resultado["ativos"]} ativos), '
            f'{qualidade["rncs"]} RNCs, {qualidade["riscos"]} riscos/melhorias e dados de Financeiro, Compras, Projetos e TI fictícios.'
        ))
