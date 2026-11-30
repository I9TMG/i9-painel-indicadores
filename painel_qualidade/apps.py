from django.apps import AppConfig


class PainelQualidadeConfig(AppConfig):
    name = "painel_qualidade"
    verbose_name = "Painel de Qualidade"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from paineis import registro
        from .setor import SETOR
        registro.registrar(SETOR)
