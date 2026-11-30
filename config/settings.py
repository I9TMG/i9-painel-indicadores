"""
Configuração do projeto de DESENVOLVIMENTO LOCAL do painel.

Este projeto existe só para rodar e testar o app `painel_rh` na sua máquina.
Na integração, apenas a pasta `painel_rh/` vai para o sistema da empresa
(veja README.md → "Integração no sistema").
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _carregar_env(caminho):
    """Lê um arquivo .env simples (CHAVE=valor) sem depender de bibliotecas externas."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_env(BASE_DIR / ".env")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-apenas-local-nao-usar-em-producao")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "paineis",          # tela inicial e peças comuns dos painéis
    "painel_rh",
    "painel_qualidade",
    "painel_financeiro",
    "painel_compras",
    "painel_projetos",
    "painel_ti",
    "dev_tools",  # só existe no ambiente local (comando de banco de teste)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Fonte dos dados (PAINEL_FONTE no .env):
#   "teste" (padrão) → tudo num PostgreSQL LOCAL com dados fictícios
#   "real"           → login num SQLite local + dados lidos do banco REAL do sistema,
#                      em conexão SOMENTE LEITURA (o PostgreSQL recusa qualquer escrita)
# ---------------------------------------------------------------------------
PAINEL_FONTE = os.environ.get("PAINEL_FONTE", "teste").strip().lower()

if PAINEL_FONTE == "real":
    DATABASES = {
        # login/sessões do Django ficam só na sua máquina — nada é criado no banco real
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "dev_local.sqlite3"},
        "sistema": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["PAINEL_REAL_DB_NAME"],
            "USER": os.environ["PAINEL_REAL_DB_USER"],
            "PASSWORD": os.environ.get("PAINEL_REAL_DB_PASSWORD", ""),
            "HOST": os.environ.get("PAINEL_REAL_DB_HOST", "localhost"),
            "PORT": os.environ.get("PAINEL_REAL_DB_PORT", "5432"),
            "OPTIONS": {
                "options": "-c default_transaction_read_only=on -c statement_timeout=30000",
                "connect_timeout": 10,
            },
        },
    }
    DATABASE_ROUTERS = ["config.roteador.BancoRealSomenteLeitura"]
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("PAINEL_DB_NAME", "painel_rh_teste"),  # precisa ter "teste" no nome
            "USER": os.environ.get("PAINEL_DB_USER", "postgres"),
            "PASSWORD": os.environ.get("PAINEL_DB_PASSWORD", ""),
            "HOST": os.environ.get("PAINEL_DB_HOST", "localhost"),
            "PORT": os.environ.get("PAINEL_DB_PORT", "5432"),
        }
    }

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "admin:login"

# ---------------------------------------------------------------------------
# Configuração dos painéis (copiar estes blocos para o settings do sistema)
# ---------------------------------------------------------------------------
_ALIAS_DADOS = "sistema" if PAINEL_FONTE == "real" else "default"  # conexão onde estão as tabelas do sistema

PAINEL_RH = {
    "DB_ALIAS": _ALIAS_DADOS,
    "GRUPOS_PERMITIDOS": ["RH", "Diretoria"],  # grupos do Django que podem ver o painel
    "CACHE_SEGUNDOS": 300,                     # resultados ficam em cache por 5 min
    "ATUALIZAR_A_CADA_SEGUNDOS": 300,          # a página busca dados novos a cada 5 min
    "MIN_GRUPO": 3,                            # recortes com menos pessoas são ocultados (LGPD)
    "TEMPLATE_BASE": "paineis/layout.html",    # trocar pelo base.html do sistema na integração
}

PAINEL_QUALIDADE = {
    "DB_ALIAS": _ALIAS_DADOS,
    "GRUPOS_PERMITIDOS": ["Qualidade", "Diretoria"],
    "CACHE_SEGUNDOS": 300,
    "ATUALIZAR_A_CADA_SEGUNDOS": 300,
    "TEMPLATE_BASE": "paineis/layout.html",
}

def _painel_setor(grupo):
    return {
        "DB_ALIAS": _ALIAS_DADOS,
        "GRUPOS_PERMITIDOS": [grupo, "Diretoria"],
        "CACHE_SEGUNDOS": 300,
        "ATUALIZAR_A_CADA_SEGUNDOS": 300,
        "TEMPLATE_BASE": "paineis/layout.html",
    }


PAINEL_FINANCEIRO = _painel_setor("Financeiro")
PAINEL_COMPRAS = _painel_setor("Compras")
PAINEL_PROJETOS = _painel_setor("Projetos")
PAINEL_TI = _painel_setor("TI")

# DDLs usados para montar o banco de teste local e os testes automatizados
PAINEL_DDLS_TESTE = [
    os.environ.get("PAINEL_DDL_TESTE", str(BASE_DIR.parent / "RH" / "DDL - Tabelas RH.sql")),
    os.environ.get("PAINEL_DDL_TESTE_QUALIDADE", str(BASE_DIR.parent / "Qualidade" / "DDL - Tabelas Qualidade.sql")),
    *[str(BASE_DIR.parent / pasta / arquivo) for pasta, arquivo in [
        ("Códigos", "DDL - Tabelas Gerais II.sql"),          # "Omie".departamentos
        ("Financeiro", "DDL - Tabelas Financeiro I.sql"),
        ("Financeiro", "DDL - Tabelas Financeiro II.sql"),
        ("Projetos", "DDL - Tabelas Projetos I.sql"),
        ("Projetos", "DDL - Tabelas Projetos II.sql"),
        ("Compras", "DDL - Tabelas Compras - Fornecedores.sql"),
        ("Compras", "DDL - Tabelas Compras.sql"),
        ("TI", "DDL - Tabelas TI.sql"),
    ]],
]
