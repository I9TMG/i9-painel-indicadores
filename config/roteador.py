class BancoRealSomenteLeitura:
    """Garante que nada do Django (migrations, login, sessões) toque o banco real ("sistema")."""

    def db_for_read(self, model, **hints):
        return "default"

    def db_for_write(self, model, **hints):
        return "default"

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == "default"
