from django.apps import AppConfig


class PainelComprasConfig(AppConfig):
    name = "painel_compras"
    verbose_name = "Painel de Compras"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from paineis import registro
        from .setor import SETOR
        registro.registrar(SETOR)
