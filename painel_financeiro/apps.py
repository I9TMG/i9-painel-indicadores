from django.apps import AppConfig


class PainelFinanceiroConfig(AppConfig):
    name = "painel_financeiro"
    verbose_name = "Painel de Financeiro"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from paineis import registro
        from .setor import SETOR
        registro.registrar(SETOR)
