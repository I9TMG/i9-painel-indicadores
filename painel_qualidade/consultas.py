"""
Consultas SQL dos painéis de Qualidade.

- Somente leitura (SELECT) sobre as tabelas qualidade_* do sistema.
- Mesma lógica de `Qualidade/consultas_indicadores_qualidade.sql`, ajustada pelo
  diagnóstico do banco real (26/11/2026).
- Compatível com PostgreSQL 12+.

Regras definidas a partir do diagnóstico:
- A situação vem do STATUS, não da data: há RNCs concluídas sem data de encerramento
  e datas de encerramento impossíveis (antes da abertura ou no futuro).
- RNC em aberto = status diferente de Concluída (CO) e Cancelada (CA).
- Datas de encerramento só entram em prazos e tempos quando são coerentes
  (status CO e data entre a abertura e hoje).
- Canceladas não entram nas análises de causa.
"""
import datetime as dt

from paineis.base import consultar, rotular

from .conf import config

# ---------------------------------------------------------------------------
# Rótulos das siglas. Siglas sem nome confirmado aparecem como estão no banco.
# ---------------------------------------------------------------------------
STATUS_RNC = {"CO": "Concluída", "EA": "Em andamento", "CA": "Cancelada"}  # "AE": ? ← confirmar
CRITICIDADE = {"A": "Alta", "M": "Média", "B": "Baixa"}
DETECTOR = {  # deduzido das siglas; confirmar com a Qualidade
    "IN": "Interno", "AI": "Auditoria interna", "AE": "Auditoria externa", "CL": "Cliente", "FO": "Fornecedor",
}
CATEGORIA_RNC = {}  # PE, SG, FA, RN, PJ, RH, MC, MO, CO, PC, SU, PR, QU, EX, SI ← confirmar
ORIGEM_RNC = {}     # PE, FA, GR, SG, RH, CO, SU, MC, FO ← confirmar
STATUS_RM = {"NI": "Não iniciado", "EA": "Em andamento", "CO": "Concluído", "CA": "Cancelado"}
TIPO_RM = {"ME": "Melhoria", "RI": "Risco"}

ORDEM_CRITICIDADE = "CASE r.criticidade WHEN 'A' THEN 1 WHEN 'M' THEN 2 WHEN 'B' THEN 3 ELSE 4 END"

_RNC_ABERTA = "r.status NOT IN ('CO', 'CA')"
_RNC_ENC_VALIDO = "r.status = 'CO' AND r.data_encerramento BETWEEN r.data_abertura AND CURRENT_DATE"
_RM_ABERTO = "r.status NOT IN ('CO', 'CA')"
_RM_CONC_VALIDO = "r.status = 'CO' AND r.data_conclusao BETWEEN r.data_registro AND CURRENT_DATE"
_NOME_USUARIO = "COALESCE(NULLIF(TRIM(CONCAT(u.first_name, ' ', u.last_name)), ''), u.username)"

PERIODOS = {"12m": ("Últimos 12 meses", 12), "24m": ("Últimos 24 meses", 24), "tudo": ("Todo o histórico", None)}


def _consultar(sql, params=None):
    return consultar(config("DB_ALIAS"), sql, params)


def _uma_linha(sql, params=None):
    linhas = _consultar(sql, params)
    return linhas[0] if linhas else {}


def _inicio_periodo(meses):
    """Primeiro dia do mês, `meses` meses atrás (incluindo o mês atual). None = sem limite."""
    if not meses:
        return dt.date(1900, 1, 1)
    hoje = dt.date.today()
    total = hoje.year * 12 + hoje.month - 1 - (meses - 1)
    return dt.date(total // 12, total % 12 + 1, 1)


# ---------------------------------------------------------------------------
# PAINEL: RNC — SITUAÇÃO E PRAZOS
# ---------------------------------------------------------------------------
def painel_rnc():
    resumo = _uma_linha(f"""
        SELECT
          COUNT(*) FILTER (WHERE {_RNC_ABERTA})                                                 AS em_aberto,
          COUNT(*) FILTER (WHERE {_RNC_ABERTA} AND r.data_prevista_conclusao < CURRENT_DATE)    AS atrasadas,
          COUNT(*) FILTER (WHERE {_RNC_ABERTA} AND r.data_prevista_conclusao IS NULL)           AS abertas_sem_prazo,
          COUNT(*) FILTER (WHERE {_RNC_ABERTA} AND r.criticidade = 'A')                         AS abertas_alta,
          COUNT(*) FILTER (WHERE r.data_abertura >= date_trunc('month', CURRENT_DATE))          AS abertas_no_mes,
          COUNT(*) FILTER (WHERE {_RNC_ENC_VALIDO}
                             AND r.data_encerramento >= date_trunc('month', CURRENT_DATE))      AS concluidas_no_mes,
          COUNT(*) FILTER (WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365) AS concluidas_12m,
          COUNT(*) FILTER (WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365
                             AND r.data_prevista_conclusao IS NOT NULL)                          AS concluidas_12m_com_prazo,
          ROUND(100.0 * COUNT(*) FILTER (WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365
                                           AND r.data_encerramento <= r.data_prevista_conclusao)
                / NULLIF(COUNT(*) FILTER (WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365
                                            AND r.data_prevista_conclusao IS NOT NULL), 0), 1)  AS pct_no_prazo_12m,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY r.data_encerramento - r.data_abertura)
                 FILTER (WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365))::numeric, 0)
                                                                                                 AS dias_mediana_12m,
          ROUND(AVG(r.data_encerramento - r.data_abertura)
                FILTER (WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365)::numeric, 1)
                                                                                                 AS dias_media_12m
        FROM qualidade_rnc r
    """)

    evolucao = _consultar(f"""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          (SELECT COUNT(*) FROM qualidade_rnc r
            WHERE r.data_abertura >= m.mes AND r.data_abertura < m.mes + INTERVAL '1 month')   AS abertas,
          (SELECT COUNT(*) FROM qualidade_rnc r
            WHERE {_RNC_ENC_VALIDO}
              AND r.data_encerramento >= m.mes AND r.data_encerramento < m.mes + INTERVAL '1 month') AS concluidas,
          (SELECT COUNT(*) FROM qualidade_rnc r
            WHERE r.data_abertura < m.mes + INTERVAL '1 month'
              AND ({_RNC_ABERTA}
                   OR ({_RNC_ENC_VALIDO} AND r.data_encerramento >= m.mes + INTERVAL '1 month')))  AS em_aberto_fim_mes
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '23 months',
                             date_trunc('month', CURRENT_DATE), INTERVAL '1 month') AS m (mes)
        ORDER BY m.mes
    """)

    idade = rotular(_consultar(f"""
        SELECT r.criticidade,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_abertura <= 30)             AS ate_30,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_abertura BETWEEN 31 AND 90) AS de_31_a_90,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_abertura BETWEEN 91 AND 180) AS de_91_a_180,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_abertura > 180)            AS mais_de_180,
          COUNT(*) AS total
        FROM qualidade_rnc r
        WHERE {_RNC_ABERTA}
        GROUP BY r.criticidade
        ORDER BY MIN({ORDEM_CRITICIDADE})
    """), "criticidade", CRITICIDADE)

    prazo_mes = _consultar(f"""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          COUNT(r.id) FILTER (WHERE r.data_encerramento <= r.data_prevista_conclusao) AS no_prazo,
          COUNT(r.id) FILTER (WHERE r.data_encerramento >  r.data_prevista_conclusao) AS fora_do_prazo,
          COUNT(r.id) FILTER (WHERE r.data_prevista_conclusao IS NULL)              AS sem_prazo
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '11 months',
                             date_trunc('month', CURRENT_DATE), INTERVAL '1 month') AS m (mes)
        LEFT JOIN qualidade_rnc r
          ON {_RNC_ENC_VALIDO}
         AND r.data_encerramento >= m.mes AND r.data_encerramento < m.mes + INTERVAL '1 month'
        GROUP BY m.mes
        ORDER BY m.mes
    """)

    tempo = rotular(_consultar(f"""
        SELECT r.criticidade,
          COUNT(*) AS concluidas,
          ROUND(AVG(r.data_encerramento - r.data_abertura)::numeric, 1) AS dias_media,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY r.data_encerramento - r.data_abertura))::numeric, 0) AS dias_mediana,
          MAX(r.data_encerramento - r.data_abertura) AS dias_maximo
        FROM qualidade_rnc r
        WHERE {_RNC_ENC_VALIDO} AND r.data_encerramento >= CURRENT_DATE - 365
        GROUP BY r.criticidade
        ORDER BY MIN({ORDEM_CRITICIDADE})
    """), "criticidade", CRITICIDADE)

    responsaveis = _consultar(f"""
        SELECT {_NOME_USUARIO} AS responsavel,
          COUNT(*)                                                         AS em_aberto,
          COUNT(*) FILTER (WHERE r.data_prevista_conclusao < CURRENT_DATE) AS atrasadas,
          COUNT(*) FILTER (WHERE r.criticidade = 'A')                      AS alta,
          MAX(CURRENT_DATE - r.data_abertura)                              AS dias_da_mais_antiga
        FROM qualidade_rnc r
        JOIN qualidade_rnc_responsaveis x ON x.rnc_id = r.id
        JOIN usuarios_customuser u ON u.id = x.customuser_id
        WHERE {_RNC_ABERTA}
        GROUP BY u.id, u.first_name, u.last_name, u.username
        ORDER BY atrasadas DESC, em_aberto DESC, responsavel
    """)

    dados = _uma_linha(f"""
        SELECT
          COUNT(*) FILTER (WHERE r.status = 'CO' AND r.data_encerramento IS NULL)              AS concluidas_sem_data,
          COUNT(*) FILTER (WHERE r.data_encerramento < r.data_abertura)                       AS encerramento_antes_abertura,
          COUNT(*) FILTER (WHERE r.data_encerramento > CURRENT_DATE)                          AS encerramento_no_futuro,
          COUNT(*) FILTER (WHERE {_RNC_ABERTA}
                             AND NOT EXISTS (SELECT 1 FROM qualidade_rnc_responsaveis x WHERE x.rnc_id = r.id)) AS abertas_sem_responsavel
        FROM qualidade_rnc r
    """)

    return {
        "resumo": resumo, "evolucao": evolucao, "idade": idade, "prazo_mes": prazo_mes,
        "tempo": tempo, "responsaveis": responsaveis, "qualidade_dados": dados,
    }


# ---------------------------------------------------------------------------
# PAINEL: RNC — ONDE E POR QUÊ
# ---------------------------------------------------------------------------
def painel_causas(periodo="12m"):
    if periodo not in PERIODOS:
        periodo = "12m"
    rotulo, meses = PERIODOS[periodo]
    inicio = _inicio_periodo(meses)
    filtro = "r.status <> 'CA' AND r.data_abertura >= %(inicio)s"
    p = {"inicio": inicio}

    total = _uma_linha(f"SELECT COUNT(*) AS rncs FROM qualidade_rnc r WHERE {filtro}", p)["rncs"]

    categorias = rotular(_consultar(f"""
        SELECT NULLIF(TRIM(r.categoria), '') AS categoria, COUNT(*) AS rncs,
          COUNT(*) FILTER (WHERE {_RNC_ABERTA}) AS em_aberto
        FROM qualidade_rnc r WHERE {filtro}
        GROUP BY 1 ORDER BY rncs DESC, 1
    """, p), "categoria", CATEGORIA_RNC)
    acumulado = 0
    for c in categorias:
        acumulado += c["rncs"]
        c["pct"] = round(100 * c["rncs"] / total, 1) if total else None
        c["pct_acumulado"] = round(100 * acumulado / total, 1) if total else None

    def distribuicao(campo, rotulos, ordem="rncs DESC, 1"):
        return rotular(_consultar(f"""
            SELECT NULLIF(TRIM(r.{campo}), '') AS codigo, COUNT(*) AS rncs,
              COUNT(*) FILTER (WHERE {_RNC_ABERTA}) AS em_aberto
            FROM qualidade_rnc r WHERE {filtro}
            GROUP BY 1 ORDER BY {ordem}
        """, p), "codigo", rotulos)

    def ranking(expr, join=""):
        return _consultar(f"""
            SELECT {expr} AS nome, COUNT(*) AS rncs, COUNT(*) FILTER (WHERE {_RNC_ABERTA}) AS em_aberto
            FROM qualidade_rnc r {join} WHERE {filtro}
            GROUP BY 1 ORDER BY rncs DESC, 1 LIMIT 15
        """, p)

    reincidencia = rotular(_consultar(f"""
        SELECT l.nome AS local, NULLIF(TRIM(r.categoria), '') AS categoria, COUNT(*) AS ocorrencias,
          COUNT(*) FILTER (WHERE {_RNC_ABERTA}) AS em_aberto,
          MIN(r.data_abertura) AS primeira, MAX(r.data_abertura) AS ultima
        FROM qualidade_rnc r JOIN qualidade_local l ON l.id = r.local_id
        WHERE {filtro}
        GROUP BY l.nome, 2 HAVING COUNT(*) >= 2
        ORDER BY ocorrencias DESC, ultima DESC
    """, p), "categoria", CATEGORIA_RNC)

    tratamento = _uma_linha(f"""
        SELECT COUNT(*) AS concluidas,
          ROUND(100.0 * COUNT(*) FILTER (WHERE TRIM(r.correcao) <> '') / NULLIF(COUNT(*), 0), 1)          AS correcao,
          ROUND(100.0 * COUNT(*) FILTER (WHERE TRIM(r.causas_principais) <> '') / NULLIF(COUNT(*), 0), 1) AS causa,
          ROUND(100.0 * COUNT(*) FILTER (WHERE TRIM(r.ishikawa_link) <> '') / NULLIF(COUNT(*), 0), 1)     AS ishikawa,
          ROUND(100.0 * COUNT(*) FILTER (WHERE TRIM(r.acao_corretiva) <> '') / NULLIF(COUNT(*), 0), 1)    AS acao_corretiva,
          ROUND(100.0 * COUNT(*) FILTER (WHERE TRIM(r.eficacia_texto) <> '') / NULLIF(COUNT(*), 0), 1)    AS eficacia,
          ROUND(100.0 * COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM qualidade_rnceficaciaimagem i WHERE i.rnc_id = r.id)
                                            OR EXISTS (SELECT 1 FROM qualidade_rnceficaciapdf f WHERE f.rnc_id = r.id))
                / NULLIF(COUNT(*), 0), 1)                                                                  AS evidencia,
          COUNT(*) FILTER (WHERE COALESCE(TRIM(r.eficacia_texto), '') = '')                                AS sem_eficacia
        FROM qualidade_rnc r
        WHERE {filtro} AND r.status = 'CO'
    """, p)

    registro = _consultar("""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          COUNT(r.id) AS rncs, COUNT(DISTINCT r.registrador_id) AS pessoas
        FROM generate_series(
               date_trunc('month', GREATEST(%(inicio)s::date, (SELECT MIN(data_abertura) FROM qualidade_rnc))),
               date_trunc('month', CURRENT_DATE), INTERVAL '1 month') AS m (mes)
        LEFT JOIN qualidade_rnc r
          ON r.status <> 'CA' AND r.data_abertura >= m.mes AND r.data_abertura < m.mes + INTERVAL '1 month'
        GROUP BY m.mes ORDER BY m.mes
    """, p)

    return {
        "periodo": {"codigo": periodo, "rotulo": rotulo, "inicio": inicio.isoformat() if meses else None},
        "periodos": [{"codigo": c, "rotulo": r} for c, (r, _) in PERIODOS.items()],
        "total": total,
        "categorias": categorias,
        "origem": distribuicao("origem", ORIGEM_RNC),
        "detector": distribuicao("detector", DETECTOR),
        "criticidade": distribuicao("criticidade", CRITICIDADE, ORDEM_CRITICIDADE.replace("r.criticidade", "MIN(r.criticidade)")),
        "locais": ranking("l.nome", "JOIN qualidade_local l ON l.id = r.local_id"),
        "equipamentos": ranking("COALESCE(e.nome, 'Sem equipamento')",
                                "LEFT JOIN qualidade_equipamento e ON e.id = r.equipamento_id"),
        "projetos": ranking("COALESCE(NULLIF(TRIM(r.projeto_cod), ''), 'Não informado')"),
        "reincidencia": reincidencia,
        "tratamento": tratamento,
        "registro": registro,
    }


# ---------------------------------------------------------------------------
# PAINEL: RISCOS E OPORTUNIDADES DE MELHORIA
# ---------------------------------------------------------------------------
def painel_riscos():
    resumo = rotular(_consultar(f"""
        SELECT r.tipo_relatorio AS tipo,
          COUNT(*) FILTER (WHERE {_RM_ABERTO})                                               AS em_aberto,
          COUNT(*) FILTER (WHERE r.status = 'NI')                                            AS nao_iniciados,
          COUNT(*) FILTER (WHERE {_RM_ABERTO} AND r.data_prevista_conclusao < CURRENT_DATE)  AS atrasados,
          COUNT(*) FILTER (WHERE {_RM_ABERTO} AND r.data_prevista_conclusao IS NULL)         AS sem_prazo,
          COUNT(*) FILTER (WHERE r.status = 'CO')                                            AS concluidos,
          COUNT(*) FILTER (WHERE r.status = 'CA')                                            AS cancelados,
          COUNT(*)                                                                           AS total,
          ROUND(100.0 * COUNT(*) FILTER (WHERE {_RM_CONC_VALIDO} AND r.data_conclusao <= r.data_prevista_conclusao)
                / NULLIF(COUNT(*) FILTER (WHERE {_RM_CONC_VALIDO} AND r.data_prevista_conclusao IS NOT NULL), 0), 1)
                                                                                             AS pct_no_prazo,
          ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY r.data_conclusao - r.data_registro)
                 FILTER (WHERE {_RM_CONC_VALIDO}))::numeric, 0)                              AS dias_mediana
        FROM qualidade_riscomelhoria r
        GROUP BY r.tipo_relatorio
        ORDER BY r.tipo_relatorio
    """), "tipo", TIPO_RM)

    status = _consultar("""
        SELECT r.tipo_relatorio AS tipo, r.status, COUNT(*) AS quantidade
        FROM qualidade_riscomelhoria r
        GROUP BY r.tipo_relatorio, r.status
    """)
    for linha in status:
        linha["tipo"] = TIPO_RM.get(linha["tipo"], linha["tipo"])
        linha["status"] = STATUS_RM.get(linha["status"], linha["status"])

    setores = _consultar(f"""
        SELECT s.nome AS setor,
          COUNT(*) FILTER (WHERE r.tipo_relatorio = 'RI') AS riscos,
          COUNT(*) FILTER (WHERE r.tipo_relatorio = 'ME') AS melhorias,
          COUNT(*) FILTER (WHERE r.tipo_relatorio NOT IN ('RI', 'ME')) AS outros,
          COUNT(*) FILTER (WHERE r.data_prevista_conclusao < CURRENT_DATE) AS atrasados,
          COUNT(*) AS em_aberto
        FROM qualidade_riscomelhoria r
        JOIN core_setororganizacional s ON s.id = r.setor_responsavel_id
        WHERE {_RM_ABERTO}
        GROUP BY s.nome
        ORDER BY em_aberto DESC, s.nome
    """)

    idade = rotular(_consultar(f"""
        SELECT r.tipo_relatorio AS tipo,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_registro <= 90)              AS ate_90,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_registro BETWEEN 91 AND 180) AS de_91_a_180,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_registro BETWEEN 181 AND 365) AS de_181_a_365,
          COUNT(*) FILTER (WHERE CURRENT_DATE - r.data_registro > 365)             AS mais_de_365
        FROM qualidade_riscomelhoria r
        WHERE {_RM_ABERTO}
        GROUP BY r.tipo_relatorio
        ORDER BY r.tipo_relatorio
    """), "tipo", TIPO_RM)

    evolucao = _consultar(f"""
        SELECT to_char(m.mes, 'YYYY-MM') AS mes,
          (SELECT COUNT(*) FROM qualidade_riscomelhoria r
            WHERE r.data_registro >= m.mes AND r.data_registro < m.mes + INTERVAL '1 month')   AS registrados,
          (SELECT COUNT(*) FROM qualidade_riscomelhoria r
            WHERE {_RM_CONC_VALIDO}
              AND r.data_conclusao >= m.mes AND r.data_conclusao < m.mes + INTERVAL '1 month') AS concluidos
        FROM generate_series(date_trunc('month', CURRENT_DATE) - INTERVAL '23 months',
                             date_trunc('month', CURRENT_DATE), INTERVAL '1 month') AS m (mes)
        ORDER BY m.mes
    """)

    origem = _consultar("""
        SELECT COALESCE(NULLIF(TRIM(r.origem), ''), 'Não informado') AS origem,
          COUNT(*) FILTER (WHERE r.tipo_relatorio = 'RI') AS riscos,
          COUNT(*) FILTER (WHERE r.tipo_relatorio = 'ME') AS melhorias,
          COUNT(*) AS total
        FROM qualidade_riscomelhoria r
        GROUP BY 1 ORDER BY total DESC, 1 LIMIT 10
    """)

    responsaveis = _consultar(f"""
        SELECT {_NOME_USUARIO} AS responsavel,
          COUNT(*)                                                         AS em_aberto,
          COUNT(*) FILTER (WHERE r.status = 'NI')                          AS nao_iniciados,
          COUNT(*) FILTER (WHERE r.data_prevista_conclusao < CURRENT_DATE) AS atrasados
        FROM qualidade_riscomelhoria r
        JOIN qualidade_riscomelhoria_responsaveis x ON x.riscomelhoria_id = r.id
        JOIN usuarios_customuser u ON u.id = x.customuser_id
        WHERE {_RM_ABERTO}
        GROUP BY u.id, u.first_name, u.last_name, u.username
        ORDER BY atrasados DESC, em_aberto DESC, responsavel
    """)

    preenchimento = _uma_linha("""
        SELECT COUNT(*) AS total,
          COUNT(legacy_id) AS legados,
          COUNT(*) FILTER (WHERE TRIM(indice_risco) <> '')         AS com_indice_risco,
          COUNT(*) FILTER (WHERE TRIM(plano_acao) <> '')           AS com_plano_acao,
          COUNT(*) FILTER (WHERE TRIM(tratamento) <> '')           AS com_tratamento,
          COUNT(*) FILTER (WHERE status = 'CO')                    AS concluidos,
          COUNT(*) FILTER (WHERE status = 'CO' AND TRIM(verificacao_eficacia) <> '') AS concluidos_com_eficacia
        FROM qualidade_riscomelhoria
    """)

    return {
        "resumo": resumo, "status": status, "setores": setores, "idade": idade, "evolucao": evolucao,
        "origem": origem, "responsaveis": responsaveis, "preenchimento": preenchimento,
    }


PAINEIS = {
    "rnc": painel_rnc,
    "causas": painel_causas,
    "riscos": painel_riscos,
}
