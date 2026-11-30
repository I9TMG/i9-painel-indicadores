from django.apps import AppConfig


class PainelTiConfig(AppConfig):
    name = "painel_ti"
    verbose_name = "Painel de TI"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from paineis import registro
        from .setor import SETOR
        registro.registrar(SETOR)
