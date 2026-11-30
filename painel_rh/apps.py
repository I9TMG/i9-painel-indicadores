from django.apps import AppConfig


class PainelRhConfig(AppConfig):
    name = "painel_rh"
    verbose_name = "Painel de RH"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from paineis import registro
        from .setor import SETOR
        registro.registrar(SETOR)
