from django.apps import AppConfig


class PainelProjetosConfig(AppConfig):
    name = "painel_projetos"
    verbose_name = "Painel de Projetos"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from paineis import registro
        from .setor import SETOR
        registro.registrar(SETOR)
