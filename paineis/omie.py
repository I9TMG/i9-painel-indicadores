"""
Conversão das colunas de TEXTO do esquema "Omie" (todas as colunas são text).

Geram trechos de SQL; nada é executado aqui. Não usam o caractere % para
poderem ser usadas em consultas com ou sem parâmetros.
"""


def data(coluna):
    """Texto → date. Aceita dd/mm/aaaa e aaaa-mm-dd (com ou sem hora). Outros formatos viram NULL."""
    return (
        f"(CASE WHEN {coluna} ~ '^\\d{{2}}/\\d{{2}}/\\d{{4}}$' THEN to_date({coluna}, 'DD/MM/YYYY') "
        f"WHEN {coluna} ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}' THEN to_date(LEFT({coluna}, 10), 'YYYY-MM-DD') END)"
    )


def valor(coluna):
    """Texto → numeric. Aceita 1234.56 e 1.234,56. Outros formatos viram NULL."""
    return (
        f"(CASE WHEN {coluna} ~ '^-?\\d+(\\.\\d+)?$' THEN {coluna}::numeric "
        f"WHEN {coluna} ~ '^-?[\\d.]+,\\d+$' THEN replace(replace({coluna}, '.', ''), ',', '.')::numeric END)"
    )


def status(coluna):
    return f"UPPER(TRIM({coluna}))"
